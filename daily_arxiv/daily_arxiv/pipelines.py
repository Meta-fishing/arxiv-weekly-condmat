# Define your item pipelines here
#
# Don't forget to add your pipeline to the ITEM_PIPELINES setting
# See: https://docs.scrapy.org/en/latest/topics/item-pipeline.html


# useful for handling different item types with a single interface
class DailyArxivPipeline:
    """元数据已在 spider 内通过批量 arXiv API 查询补齐（见 spiders/arxiv.py）。

    保留此管道仅为兼容 settings.py 中的 ITEM_PIPELINES 配置，不再发起任何请求。
    """

    def process_item(self, item: dict, spider):
        item.setdefault("pdf", f"https://arxiv.org/pdf/{item['id']}")
        item.setdefault("abs", f"https://arxiv.org/abs/{item['id']}")
        return item