"""Generate per-topic weekly digests (Chinese) from the AI-enhanced paper list.

Reads `{date}_AI_enhanced_{language}.jsonl`, groups papers into the site's
three focus topics (cuprate superconductivity / strongly-correlated numerics /
cavity QED), and asks the LLM for a structured weekly digest per topic.

Output: `data/{date}_digest_zh.json`
    {
      "date": "2026-11-30",
      "topics": [
        {
          "id": "cuprate",
          "title": "铜氧化物超导",
          "paper_count": 7,          # matched papers this week
          "overview": "...",          # 200-300 字本周概述
          "highlights": [{"id": "...", "title": "...", "comment": "..."}],
          "trend": "..."              # 趋势观察
        }
      ]
    }
Topics with no matched papers are omitted.
"""

import os
import json
import sys
import argparse
from typing import List, Dict

import dotenv
from pydantic import BaseModel, Field
from langchain_openai import ChatOpenAI
from langchain.prompts import (
    ChatPromptTemplate,
    SystemMessagePromptTemplate,
    HumanMessagePromptTemplate,
)

from runtime import build_chat_openai_kwargs

if os.path.exists('.env'):
    dotenv.load_dotenv()

# 与 js/app.js 中 DEFAULT_KEYWORDS 的三个方向保持一致
TOPICS = [
    {
        "id": "cuprate",
        "title": "铜氧化物超导",
        "keywords": [
            "cuprate", "copper oxide", "copper-oxide",
            "high-temperature superconductivity", "high-Tc",
            "pseudogap", "stripe order",
        ],
    },
    {
        "id": "numerics",
        "title": "强关联数值计算",
        "keywords": [
            "DMRG", "density matrix renormalization", "tensor network",
            "quantum Monte Carlo", "exact diagonalization", "DMFT",
            "dynamical mean-field", "quantum many-body scar",
            "neural quantum state", "quantum cluster",
        ],
    },
    {
        "id": "cavity",
        "title": "cavity-QED 与光-物质相互作用",
        "keywords": [
            "cavity QED", "cavity-QED", "cavity quantum electrodynamics",
            "cavity", "photon-dressed", "light-induced",
            "cavity-mediated", "cavity QED",
        ],
    },
]

# 每个方向最多送给 LLM 的论文数（控制 token 用量；paper_count 仍是全量匹配数）
MAX_PAPERS_PER_TOPIC = 25

SYSTEM_PROMPT = """你是一位凝聚态物理领域的学术编辑，负责为物理学研究人员撰写本周 arXiv 论文周报。
读者是研究「{topic}」方向的专业科研人员，关心的核心是：新现象、新方法、以及与该方向相关的突破性进展。
请严格只根据给出的论文列表撰写内容，不要编造列表中不存在的论文或结果。
所有内容使用{language}撰写，术语准确、表达凝练。"""

HUMAN_TEMPLATE = """本周（arXiv 抓取日期 {date}）共有 {paper_count} 篇论文与「{topic}」方向相关。
以下是其中最重要的 {shown} 篇论文（标题 + 摘要/AI 摘要）：

{papers}

请输出该方向的周报，包含：
1. overview：本周总体概述（200-300 字），概括本周围绕该方向的主要进展与主题；
2. highlights：从中挑选 2-5 篇最值得关注的论文，每篇给出一句凝练的点评（comment，不超过 80 字），id 必须与输入一致；
3. trend：一句话趋势观察（该方向本周呈现出什么动向）。"""


class Highlight(BaseModel):
    id: str = Field(description="论文的 arXiv id，必须与输入一致")
    title: str = Field(description="论文标题")
    comment: str = Field(description="一句话中文点评，不超过 80 字")


class TopicDigest(BaseModel):
    overview: str = Field(description="本周该方向总体概述，200-300 字")
    highlights: List[Highlight] = Field(description="2-5 篇重点论文及一句话点评")
    trend: str = Field(description="一句话趋势观察")


def parse_args():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=str, required=True,
                        help="AI enhanced jsonl file, e.g. data/2026-11-30_AI_enhanced_Chinese.jsonl")
    parser.add_argument("--date", type=str, default=None,
                        help="digest date label (default: derived from --data filename)")
    parser.add_argument("--out", type=str, default=None,
                        help="output json path (default: data/<date>_digest_zh.json)")
    return parser.parse_args()


def derive_date(data_path: str) -> str:
    base = os.path.basename(data_path)
    # 2026-11-30_AI_enhanced_Chinese.jsonl -> 2026-11-30
    return base.split("_")[0]


def paper_brief(item: Dict) -> str:
    """LLM 输入用的论文简介：优先 AI tldr，其次截断的 summary。"""
    ai = item.get("AI") or {}
    tldr = (ai.get("tldr") or "").strip()
    if tldr and "failed" not in tldr.lower() and "unavailable" not in tldr.lower():
        body = tldr
    else:
        body = item.get("summary", "").strip()
    if len(body) > 400:
        body = body[:400] + "..."
    return body


def match_topics(item: Dict) -> List[str]:
    text = (item.get("title", "") + "\n" + item.get("summary", "")).lower()
    matched = []
    for topic in TOPICS:
        if any(kw.lower() in text for kw in topic["keywords"]):
            matched.append(topic["id"])
    return matched


def build_chain(model_name: str, base_url: str, api_key: str):
    llm = ChatOpenAI(
        **build_chat_openai_kwargs(
            model_name=model_name,
            base_url=base_url,
            api_key=api_key,
        )
    ).with_structured_output(TopicDigest, method="function_calling")

    prompt = ChatPromptTemplate.from_messages([
        SystemMessagePromptTemplate.from_template(SYSTEM_PROMPT),
        HumanMessagePromptTemplate.from_template(template=HUMAN_TEMPLATE),
    ])
    return prompt | llm


def main():
    args = parse_args()
    model_name = os.environ.get("MODEL_NAME", "gpt-4o-mini")
    base_url = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1")
    api_key = os.environ.get("OPENAI_API_KEY", "")
    language = os.environ.get("LANGUAGE", "Chinese")
    date = args.date or derive_date(args.data)
    out_path = args.out or os.path.join(
        os.path.dirname(args.data), f"{date}_digest_zh.json"
    )

    data = []
    with open(args.data, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line:
                data.append(json.loads(line))

    # 按方向分组（一篇论文可属于多个方向）
    by_topic: Dict[str, List[Dict]] = {t["id"]: [] for t in TOPICS}
    for item in data:
        for tid in match_topics(item):
            by_topic[tid].append(item)

    chain = build_chain(model_name, base_url, api_key)
    print(f"Connect to: {model_name}", file=sys.stderr)

    topics_out = []
    for topic in TOPICS:
        papers = by_topic[topic["id"]]
        if not papers:
            print(f"[skip] {topic['title']}: no matched papers", file=sys.stderr)
            continue

        shown = papers[:MAX_PAPERS_PER_TOPIC]
        papers_text = "\n\n".join(
            f"[{i + 1}] id: {p['id']}\ntitle: {p['title']}\n{paper_brief(p)}"
            for i, p in enumerate(shown)
        )

        print(f"[gen ] {topic['title']}: {len(papers)} matched, "
              f"{len(shown)} sent to LLM", file=sys.stderr)
        digest: TopicDigest = chain.invoke({
            "topic": topic["title"],
            "language": language,
            "date": date,
            "paper_count": len(papers),
            "shown": len(shown),
            "papers": papers_text,
        })

        topics_out.append({
            "id": topic["id"],
            "title": topic["title"],
            "paper_count": len(papers),
            "overview": digest.overview,
            "highlights": [h.model_dump() for h in digest.highlights],
            "trend": digest.trend,
            # 文献引用：由程序从匹配论文生成（作者、标题、arXiv 链接）
            "references": [
                {
                    "id": p["id"],
                    "title": p.get("title", ""),
                    "authors": p.get("authors", []),
                    "url": p.get("abs") or f"https://arxiv.org/abs/{p['id']}",
                }
                for p in papers[:50]
            ],
        })

    if not topics_out:
        print("No topic has matched papers; digest not generated.", file=sys.stderr)
        sys.exit(0)

    with open(out_path, "w", encoding="utf-8") as f:
        json.dump({"date": date, "topics": topics_out}, f, ensure_ascii=False, indent=2)
    print(f"Digest written: {out_path}", file=sys.stderr)


if __name__ == "__main__":
    main()
