import os
import re

import scrapy
import arxiv


class ArxivSpider(scrapy.Spider):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        categories = os.environ.get("CATEGORIES") or "cond-mat.str-el,cond-mat.quant-gas"
        categories = categories.split(",")
        # 保存目标分类列表（有序），用于归属板块与后续验证
        self.target_categories_ordered = list(map(str.strip, categories))
        self.target_categories = set(self.target_categories_ordered)
        self.start_urls = [
            f"https://arxiv.org/list/{cat}/recent?show=2000" for cat in self.target_categories
        ]  # 起始URL（/recent 页面覆盖最近5个工作日的论文，适合每周抓取一次；
        # ?show=2000 一次性展示全部条目，避免分页遗漏）
        self._listings_done = 0
        self._pending = {}  # arxiv_id -> categories（在 listing 页解析阶段收集）

    name = "arxiv"  # 爬虫名称
    allowed_domains = ["arxiv.org"]  # 允许爬取的域名

    # 每个批次最多查询多少个 ID（arXiv API 的 id_list 一次请求不宜过长）
    ID_CHUNK_SIZE = 100

    def _target_first(self, cats):
        """把命中的目标分类排到首位（决定论文归属板块），其余保持原顺序。

        避免交叉论文（如主分类 quant-ph、交叉到 quant-gas）在展示时被归入
        目标分类之外的板块。
        """
        cats = list(cats)
        for target in self.target_categories_ordered:
            if target in cats:
                return [target] + [c for c in cats if c != target]
        return cats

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
                    self._pending[arxiv_id] = list(paper_categories)
                    self.logger.info(f"Found paper {arxiv_id} with categories {paper_categories}")
                else:
                    self.logger.debug(f"Skipped paper {arxiv_id} with categories {paper_categories} (not in target {self.target_categories})")
            else:
                # 如果无法获取分类信息，记录警告但仍然收录（保持向后兼容）
                self.logger.warning(f"Could not extract categories for {arxiv_id}, including anyway")
                self._pending[arxiv_id] = []

        # 所有分类的 listing 页都解析完后，一次性批量获取元数据
        # （批量查询只消耗 2~3 次 API 调用，避免逐篇请求被 arXiv 限流/封禁）
        self._listings_done += 1
        if self._listings_done == len(self.start_urls):
            yield from self._enrich_all()

    def _enrich_all(self):
        ids = list(self._pending)
        if not ids:
            self.logger.error("No papers matched in listings; skipping enrichment")
            return

        # 首选：批量 arXiv API 查询（2~3 次调用，符合 ToS 每 3 秒 1 次请求的限制）
        client = arxiv.Client(
            page_size=200,
            delay_seconds=3,
            num_retries=3,
        )
        fetched = {}
        for i in range(0, len(ids), self.ID_CHUNK_SIZE):
            chunk = ids[i:i + self.ID_CHUNK_SIZE]
            search = arxiv.Search(id_list=chunk)
            try:
                for paper in client.results(search):
                    fetched[paper.get_short_id().split("v")[0]] = paper
            except Exception as e:
                self.logger.error(f"arXiv API batch query failed for chunk {i // self.ID_CHUNK_SIZE + 1}: {e}")

        self.logger.info(f"arXiv API returned {len(fetched)} / {len(ids)} papers")

        if fetched:
            for arxiv_id, paper in fetched.items():
                yield {
                    "id": arxiv_id,
                    "pdf": f"https://arxiv.org/pdf/{arxiv_id}",
                    "abs": f"https://arxiv.org/abs/{arxiv_id}",
                    "authors": [a.name for a in paper.authors],
                    "title": paper.title,
                    "categories": self._target_first(paper.categories),
                    "comment": paper.comment,
                    "summary": paper.summary,
                }
            return

        # 兜底：arXiv API 被限流/封禁（403/429）时，直接抓取 abs 页面 HTML。
        # robots.txt 允许 /abs，Crawl-delay 15 秒由 Scrapy 自动遵守（约 200 篇 ≈ 50 分钟）。
        self.logger.warning(
            "arXiv API unavailable; falling back to abs-page scraping "
            "(slower, ~15s/paper per robots.txt crawl-delay)"
        )
        for arxiv_id in ids:
            yield scrapy.Request(
                url=f"https://arxiv.org/abs/{arxiv_id}",
                callback=self.parse_abs,
                meta={"arxiv_id": arxiv_id},
            )

    def parse_abs(self, response):
        """从 arXiv abs 页面直接提取元数据（API 不可用时的兜底路径）。"""
        arxiv_id = response.meta["arxiv_id"]

        title = "".join(response.css("h1.title.mathjax ::text").getall())
        title = title.replace("Title:", "", 1).strip()

        authors = [a.strip() for a in response.css("div.authors a::text").getall() if a.strip()]

        abstract = "".join(response.css("blockquote.abstract.mathjax ::text").getall())
        abstract = abstract.replace("Abstract:", "", 1)
        abstract = abstract.replace("△ Less", "").replace("▽ More", "").strip()

        comment_texts = response.css("td.tablecell.comments ::text").getall()
        comment = " ".join(t.strip() for t in comment_texts if t.strip()) or None

        yield {
            "id": arxiv_id,
            "pdf": f"https://arxiv.org/pdf/{arxiv_id}",
            "abs": f"https://arxiv.org/abs/{arxiv_id}",
            "authors": authors,
            "title": title,
            "categories": self._target_first(self._pending.get(arxiv_id, [])),
            "comment": comment,
            "summary": abstract,
        }
