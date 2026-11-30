import scrapy
import os
import re


class ArxivSpider(scrapy.Spider):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        categories = os.environ.get("CATEGORIES") or "cond-mat.str-el,cond-mat.quant-gas"
        categories = categories.split(",")
        # 保存目标分类列表，用于后续验证
        self.target_categories = set(map(str.strip, categories))
        self.start_urls = [
            f"https://arxiv.org/list/{cat}/recent?show=2000" for cat in self.target_categories
        ]  # 起始URL（/recent 页面覆盖最近5个工作日的论文，适合每周抓取一次；
        # ?show=2000 一次性展示全部条目，避免分页遗漏）

    name = "arxiv"  # 爬虫名称
    allowed_domains = ["arxiv.org"]  # 允许爬取的域名

    def parse(self, response):
        # 提取页面顶部锚点（含标签文本）
        # /new 页面的锚点按子列表划分："New submissions" / "Cross-lists" / "Replacement submissions"
        # /recent 页面的锚点按天划分（如 "Mon, 30 Nov 2026"），不含 Replacement 子列表
        anchors = []
        replacement_threshold = None
        for li in response.css("div[id=dlpage] ul li"):
            href = li.css("a::attr(href)").get()
            label = (li.css("a::text").get() or "").lower()
            if href and "item" in href:
                anchor_id = int(href.split("item")[-1])
                anchors.append(anchor_id)
                if "replacement" in label:
                    replacement_threshold = anchor_id

        # 遍历每篇论文的详细信息
        for paper in response.css("dl dt"):
            paper_anchor = paper.css("a[name^='item']::attr(name)").get()
            if not paper_anchor:
                continue

            paper_id = int(paper_anchor.split("item")[-1])
            # 仅跳过 "Replacement submissions" 子列表（/recent 页面不存在该子列表，不会跳过任何论文）
            if replacement_threshold is not None and paper_id >= replacement_threshold:
                continue

            # 获取论文ID
            abstract_link = paper.css("a[title='Abstract']::attr(href)").get()
            if not abstract_link:
                continue

            arxiv_id = abstract_link.split("/")[-1]

            # 获取对应的论文描述部分 (dd元素)
            paper_dd = paper.xpath("following-sibling::dd[1]")
            if not paper_dd:
                continue

            # 提取论文分类信息 - 在subjects部分
            # 注意：必须使用完整 subjects 行（含交叉分类），而不仅是 primary-subject，
            # 否则主分类为 quant-ph 等、但交叉分类为 cond-mat.quant-gas 的论文会被漏掉
            subjects_texts = paper_dd.css(".list-subjects ::text").getall()
            if subjects_texts:
                subjects_text = " ".join(t.strip() for t in subjects_texts if t.strip())
            else:
                subjects_text = paper_dd.css(".list-subjects::text").get()

            if subjects_text:
                # 解析分类信息，通常格式如 "Strongly Correlated Electrons (cond-mat.str-el)"
                # 提取括号中的分类代码
                categories_in_paper = re.findall(r'\(([^)]+)\)', subjects_text)

                # 检查论文分类是否与目标分类有交集
                paper_categories = set(categories_in_paper)
                if paper_categories.intersection(self.target_categories):
                    yield {
                        "id": arxiv_id,
                        "categories": list(paper_categories),  # 添加分类信息用于调试
                    }
                    self.logger.info(f"Found paper {arxiv_id} with categories {paper_categories}")
                else:
                    self.logger.debug(f"Skipped paper {arxiv_id} with categories {paper_categories} (not in target {self.target_categories})")
            else:
                # 如果无法获取分类信息，记录警告但仍然返回论文（保持向后兼容）
                self.logger.warning(f"Could not extract categories for {arxiv_id}, including anyway")
                yield {
                    "id": arxiv_id,
                    "categories": [],
                }
