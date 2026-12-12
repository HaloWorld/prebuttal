"""Offline evidence pack, with no remote dispatch mode."""
from collections import Counter
from xml.etree import ElementTree as ET
import gzip
import json
import re

from .base import OUT,LOCK_HASH,QUOTA,K2,SEED,digest,get,save,sha,wire,start
from .enroll import validate
from .measure import totals,reference
from .visual import verify
from ..protocol import ordered_v1,reference_check
from .. import billing


def tests():
    path=OUT/"tests.xml"
    root=ET.parse(path)
    groups=Counter()
    for t in root.findall(".//testcase"):
        name=t.attrib["classname"]
        if "test_vault" in name:group="stage3a_v2"
        elif "test_stage3a" in name:group="stage3a"
        elif name.startswith(("tests.","test_")):group="product"
        else:raise ValueError(name)
        groups[group]+=1
    errors={tag:len(root.findall(".//"+tag)) for tag in ("failure","error","skipped")}
    if len(groups)!=3 or any(errors.values()):raise ValueError("offline tests incomplete")
    result=dict(passed=sum(groups.values()),groups=dict(groups),junit_sha256=digest(path),**errors)
    save("tests.json",result)
    return result


def billcheck(rows):
    bill=get("billing.json")
    for k,path in [("binding","binding.json"),("cohorts","cohorts.lock.json"),("dry_run","dry-run.jsonl.gz"),("ordered_v1","ordered-v1.json.gz")]:
        if bill[k+"_sha256"]!=digest(OUT/path):raise ValueError("invalid dry-run binding")
    projected=[json.loads(s) for s in gzip.decompress((OUT/"dry-run.jsonl.gz").read_bytes()).splitlines()]
    ctrls=get("ordered-v1.json.gz")
    seen={(v["blind_id"],v["arm"],v["rep"]):v for v in projected}
    if len(projected)!=len(seen) or len(projected)!=1060:raise ValueError("projection count")
    for r in rows:
        k=r["blind_id"]
        pack=get(f"packets/{k}.json.gz")
        expected=ordered_v1(pack["introduction"])
        if wire(expected)!=wire(ctrls[k]) or sha(wire(expected).encode())!=seen[k,"V1","r1"]["ordered_wire_sha256"]:
            raise ValueError("V1 order or content drift")
        material=billing.material(pack,"V-Smart")
        for rep in ("r1","r2") if r["k2"] else ("r1",):
            claim,body=seen[k,"claims",rep],seen[k,"B",rep]
            if (claim["images"] or body["images"]!=len(material[1])
                    or body["image_sequence_sha256"]!=material[2] or not body["slot_placeholder"]):
                raise ValueError("invalid B evidence")
    if not all(bill[k]==v for k,v in totals(projected,300,80).items()):
        raise ValueError("inconsistent cost")
    return bill


def merge_coverage(original,extended):
    if set(original)!=set(extended) or any(v["n"]!=original[k]["n"] for k,v in extended.items()):
        raise ValueError("mismatched historical coverage")
    return {k:{**v,"forum":original[k]["forum"]} for k,v in extended.items()}


def make_summary():
    parent=start()
    if reference_check()!=parent["stage1b_controls"]:raise ValueError("control bytes")
    rows=validate()
    checks=get("crosscheck.json")
    if checks["binding"]!=digest(OUT/"binding.json") or checks["hits"] or checks["n"]!=300 or (
        checks["extended_sha256"]!=digest(OUT/"private/extended-identity.json.gz")):
        raise ValueError("unresolved identities")
    visual=verify()
    save("audit/visual-audit.json",visual)
    bill=billcheck(rows)
    baseline=get("human.json")
    if reference(rows)!=baseline:raise ValueError("human estimates do not replay")
    log=get("admission.json")
    reports={r["blind_id"]:get("decisions/"+r["blind_id"]+".json") for r in rows}
    votes=[v for r in rows for v in r["votes"]]
    history=get("corrected/overlap.json")
    audited=get("corrected/identity-audit.json")
    issues=get("corrected/diff.json")
    previous=set(v["blind_id"] for seq in log.values() for v in seq)
    parsed={p.stem:get(p.relative_to(OUT)) for p in (OUT/"downloads").glob("*.json")}
    reasons=Counter(x for t in log.values() for e in t if not e["admitted"] for x in e["reasons"])
    check=checks["checks"]
    section_audit=[]
    for k,r in reports.items():
        path=OUT/f"section-audit/{k}.json"
        if not path.exists():continue
        changes=get(path.relative_to(OUT))
        before,after=changes["before"],changes["after"]
        if (not changes["body_and_pages_unchanged"] or before["raw_pdf_sha256"]!=r["raw_pdf_sha256"]
                or after["packet_sha256"]!=r["packet_sha256"] or after["intro_bounds"]!=r["intro_bounds"]):
            raise ValueError("section trace drift")
        section_audit.append(dict(blind_id=k,before=before["intro_bounds"],after=after["intro_bounds"],
            chars_before=before["intro_chars"],chars_after=after["intro_chars"],file_sha256=digest(path)))
    save("audit/section-boundaries.json",section_audit)
    warnings=Counter()
    for k in reports:
        for txt in get(f"native/{k}.json")["warnings"].values():
            warnings["render_warnings"]+=1
            if any(s in txt.lower() for s in ("color space","premature end","any cmaps")):
                warnings["second_render_recommended"]+=1
    renderer=get("audit/renderer-comparison.json")
    if len(renderer)!=warnings["render_warnings"] or any(r["raw"]!=reports[r["blind_id"]]["raw_pdf_sha256"] for r in renderer):
        raise ValueError("incomplete renderer comparison")
    from ..masking import original_reader
    _,gate=original_reader()
    quality=[]
    for key,info in reports.items():
        pack=get(f"packets/{key}.json.gz")
        t="\n".join(b["text"] for b in pack["blocks"] if b["kind"]!="page")
        quality.append(dict(blind_id=key,intro_chars=info["intro_chars"],
                 body_words=len(re.findall(r"\b[A-Za-z]{2,}\b",t)),
                 special_fraction=len(gate.SPECIAL.findall(t))/len(t),
                 hole_markers=gate.HOLE.findall(t),alerts=info["diagnostics"]))
    save("audit/text-diagnostics.json",quality)
    offline_failures=list((OUT/"transport-failures").glob("*/attempt-*.json"))
    if any(not parsed[f.parent.name]["ok"] for f in offline_failures):
        raise ValueError("transport issue still unresolved")
    if bill["by_request_type"]["B-r1"]["images"]!=sum(r["included"] for r in reports.values()):
        raise ValueError("image count")
    if len(rows)!=300 or dict(Counter(x["tier"] for x in rows if x["k2"]))!=K2:
        raise ValueError("unexpected enrollment count")
    manifest={f:digest(OUT/f) for f in ("supplement.lock.json","cohorts.lock.json","binding.json","corrected/queue.lock.json",
              "corrected/identity-audit.json","corrected/diff.json","admission.json","human.json","billing.json","tests.xml",
              "audit/visual-audit.json","audit/text-diagnostics.json","audit/section-boundaries.json","audit/renderer-comparison.json","crosscheck.json","private/ratings.json","dry-run.jsonl.gz","ordered-v1.json.gz")}
    return dict(stage="3A-v2",paid_model_calls=0,all_model_requests=0,server_token_counts=0,actual_usd=0,stage3b_authorized=False,
        protocol_sha256=LOCK_HASH,hashes=manifest,registration=get("supplement.lock.json"),
        eligible=300,strata=QUOTA,repeat_n=80,repeat_strata=K2,
        sources=get("funnel.json"),identity={**history,"confirmed_forum_matches":sum("forum" in r["signals"] and bool(r["pools"]) for r in audited),
            "remaining_enrolled_matches":len(checks["hits"]),"extended_coverage":merge_coverage(history["coverage"],checks["coverage"]),
            "forum_author_on_first_page":sum(r["author_witnesses"]>0 for r in check),
            "title_or_abstract_without_author":[[r["official_title_on_v1"],r["official_abstract_on_v1"]] for r in check if not r["author_witnesses"]],
            "current_registry_differences":sum(r["forum_vs_catalog_title"]<75 and r["forum_vs_catalog_abstract"]<65 for r in check),
            "corrected_statuses":len(issues["status_changes"]),"first_choice_replacements":sum(len(r["incoming"]) for r in issues["first_choice_change"].values())},
        chronology=dict(registered_votes=len(votes),first_review_margin_seconds_min=min(v["review_margin_seconds"] for v in check),
                        month_histogram=dict(sorted(Counter(v["submission_month"] for v in check).items())),
                        all_v1_verified=True,recorded_review_ids=sum(v["all_review_ids"] for v in check),
                        papers_two_or_more=len(rows),withdrawn_previously_active=60),
        intake=dict(minimum_body_words=min(r["body_words"] for r in quality),
                    minimum_intro_chars=min(r["intro_chars"] for r in quality),
                    maximum_special_fraction=max(r["special_fraction"] for r in quality),
                    hole_alerts=sum(bool(r["hole_markers"]) for r in quality),corrected_introductions=len(section_audit),recovered_transport=len({f.parent.name for f in offline_failures}),renderer_pages=len(renderer),
                    max_mean_absolute_difference=max([v["mean_abs_diff"] for v in renderer] or [0]),
                    boundaries_restored=sum(get(p.relative_to(OUT))["after"]["admitted"] for p in (OUT/"boundary-review").glob("*.json")),inspected={t:len(g) for t,g in log.items()},replaced=sum(map(len,log.values()))-300,
                    rejection_reasons=dict(reasons),cached_PDF=sum(v["ok"] for v in parsed.values()),
                    cached_outside_prefix=len(set(parsed)-previous),observed_download_failures=sum(not v["ok"] for v in parsed.values()),
                    native_and_optical_pages=sum(v["optical_pages"] for v in reports.values()),
                    diagnostics=dict(Counter(x for v in reports.values() for x in v["diagnostics"])),page_diagnostics=dict(warnings)),
        audit={k:v for k,v in visual.items() if k not in ("records","retained_initial_pages")},human=baseline,billing=bill,tests=tests())


def ci(v):
    lo,hi=v["ci95"]
    return f'{v["value"]:.3f} [{lo:.3f}, {hi:.3f}]'


def table(head,rows):
    return "\n".join("| "+" | ".join(map(str,row))+" |" for row in [head,["---"]+["---:"]*(len(head)-1),*rows])


def usd(v,n=4):
    return "$"+format(v,"."+str(n)+"f")


def report(s):
    identity=s["identity"]
    intake=s["intake"]
    source=s["sources"]
    dates=s["chronology"]
    test=s["tests"]
    bill=s["billing"]
    total=bill["design"]
    first=bill["first_read_claims_and_B"]
    b=bill["calibration"]
    exact=identity["confirmed_forum_matches"]
    lines=["# Stage 3A-v2 · ICLR 2025 答辩前原生 PDF 终考队列",
        "**已锁 300 篇，正式重跑 80 篇，V-Smart。** 本轮只报告人类参照、材料质量和离线预算。模型请求、服务端计数、付费调用均为 0，实付 $0。未启动 Stage 3B。",
        "## 1. 继承与补充登记",
        f"原协议 SHA-256 为 \u0060{LOCK_HASH}\u0060。[补充登记](supplement.lock.json) SHA-256 为 \u0060{s['hashes']['supplement.lock.json']}\u0060。",
        "原协议字节不变。按用户确认，第 3 道门槛由 80 篇正式重跑判定，全部数值阈值与单侧 95% 精确上限不变。若有效配对恰有 80 篇，零次跳分的单侧精确上限约 3.68%，一次跳分就会超过 5%。不对缺失配对假定零跳分。",
        "Arm B 继承 Stage 1B 的 gpt-6.2-sol medium，claims SELECT 上限 1,280，GENERAL + RISKS 上限 5,632，先七维及综合分再写风险。V1 K=1 先保留意见后评分，上限 4,000。equal 是主判据。保留 value_weighted_comp、equal_minus_comp、direct、99 篇开发稿的两组冻结系数和五折分层折外校准。本轮没有拟合或打分，不检索前作。禁止利用本次盘点调参。",
        "## 2. 筛选和时序",
        f"从 UKP 的 {source['ukp']:,} 个论坛和 jer25 的 {source['jer25']:,} 条记录交叉核查。核验 venueid、决定、论坛、直接回复、正式邀请、签名去重、原文哈希、修订时间、首个作者回复和分数。修订须严格早于 2024-11-13 00:00 UTC。首审取所有正式评审的最早创建时间，包括后来被修改的评审。未用 UKP 均分或最终评分替代原票。",
        "撤稿须在 11 月 12 日的快照中仍在审且已有至少两票，至少两张合规票在该 UTC 日前已创建，最终状态为撤稿。这是顺序证据，没有推定具体撤稿时刻。排除 Desk Reject 和冲突状态。",
        "本地 11 个经哈希校验的 arXiv 分片提供 v1 时间戳。只取明确 v1、编号月不晚于 2410、提交严格早于首审及发布界线的论文。用官方版本化 PDF 复核首页水印的版本和日期。仅下载公开 PDF 联网，单连接间隔至少 3.2 秒。这能隔离答辩后的改稿，不能证明 arXiv 与 OpenReview 原送审件字节相同。"]
    steps=("official","explicit_v1","two_votes","outcome_bound","chronology")
    lines.append(table(["档次","状态一致","月份及 v1","≥2 早票","结果佐证","严格时序","排重后","按序检查","准入","K=2"],
        [[t,*[source["stages"][a][t] for a in steps],identity["remaining"][t],intake["inspected"][t],n,K2[t]] for t,n in QUOTA.items()]))
    lines.extend([f"共核对入组论文的 {dates['recorded_review_ids']:,} 个正式评审 ID，保留 {dates['registered_votes']:,} 张早票。每篇至少两票。v1 提交到首条评审的最短间隔为 {dates['first_review_margin_seconds_min']/60:.2f} 分钟。见[来源筛选](funnel.json)。",
        "## 3. 稿件隔离与准入",
        f"历史池共隔离 {identity['exclusions']['historical_overlap']} 篇，其中论坛号匹配 {exact} 篇，其余为题名近似。另隔离池内重复或近似记录 {identity['exclusions']['internal_duplicate']} 条，保留 {sum(identity['remaining'].values()):,} 篇候选。跨池计数有重叠。近似隔离不可当成确认重复。",
        "沿用历史稿件族与引言 16 词片段匹配，叠加论坛、arXiv 基号、哈希、规范化题名与摘要。最长公共子序列相似度达到 0.75 即保守隔离，达到 0.90 单列高相似。入组后以实际 v1 摘要、匿名引言及 PDF 哈希复核。",
        f"源表的 Markdown 自动题名误含章节名等占位词。按用户确认仅用官方题名和有来源的别名，原种子与阈值不变，更正 {identity['corrected_statuses']} 条状态，首选名单仅 1 篇 Oral 变动。见[两版差异](corrected/diff.json)。正式抽查以纠正后顺序为准。",
        table(["对照池","N","论坛号","arXiv","摘要或首页文字","题名与引言","隔离命中","入组后命中"],
           [[role,v["n"],v["forum"],v["arxiv"],v["abstract_or_front"],v["title_and_intro"],identity["observed_by_pool"][role],0]
            for role,v in identity["extended_coverage"].items()]),
        f"版本复核仅作身份核查，不用于挑稿。{identity['current_registry_differences']} 篇在现行 arXiv 目录中与论坛题名、摘要均差异较大，使用带版本号的 v1 首页核查。{identity['forum_author_on_first_page']} 篇可在原始首页匹配到论坛作者全名，其余稿件的论坛题名、摘要匹配度（百分数）为 {wire(identity['title_or_abstract_without_author'])}。匿名输入不带这些核查字段。",
        "未发现准入稿与历史池重合。部分旧稿缺少论坛号、可用摘要或公共编号，无法排除所有改名或无标识的跨版本重合。未重新打开旧 CCF 留出 PDF。见[身份审计](corrected/identity-audit.json)和[二次复核](crosscheck.json)。",
        f"按协议种子 \u0060{SEED}\u0060 分档排序，各取首批合格稿。[逐篇准入](admission.json)记录实际检查 {sum(intake['inspected'].values())} 篇、替补 {intake['replaced']} 篇。拦截原因计数 {wire(intake['rejection_reasons'])}。缓存 PDF {intake['cached_PDF']} 份，正式检查前缀外的缓存记录 {intake['cached_outside_prefix']} 条均不计入。[锁定名单](cohorts.lock.json) SHA-256 为 \u0060{s['hashes']['cohorts.lock.json']}\u0060。",
        f"章节复核以明确的第 1 节编号、标题字形和第 2 节边界识别引言标题的一处字母误拼。对所有稿件使用同一规则，复核恢复 {intake['boundaries_restored']} 篇，保留原顺位。另按同级第 2 节、字体与目录位置统一复查，修正 {intake['corrected_introductions']} 篇的引言范围，逐篇确认正文块与页图未变。详见[引言边界记录](audit/section-boundaries.json)。",
        f"对入组稿件的 {intake['native_and_optical_pages']:,} 页读取原生文字并做 140 dpi 光学核查。在 150 dpi 页图和编号文字同步处理署名、单位、联系方式、项目链接、边栏、致谢及出版痕迹。V-Smart 保留全主文及有图表、题注、矢量或不确定图形的附录页，保留两部分科学文字。未修改原 PDF。",
        f"每档 6 篇，逐篇核看匿名首页与随机正文页，另对最终 JPEG 重新识别并核查对应匿名文字。正式抽查 30 篇 60 页，终检残余身份线索 0 项、未决 0 项。未更换抽查论文。原抽查页全部留档，修正目录误识后依同一种子补查了引言之后的正文，合计 {s['audit']['total_distinct_pages']} 个不同页面。见[逐页审计](audit/visual-audit.json)。抽查不能保证全库绝无泄漏，认出须弃权。部分页图因保守遮盖出现文字空白。",
        f"有 {intake['recovered_transport']} 篇一度因连续连接超时未能取回，保留原失败记录并按同一版本重试，未因瞬时网络故障更换样本。用第二套引擎复核 [渲染告警页](audit/renderer-comparison.json) 共 {intake['renderer_pages']} 页，缩略图平均绝对灰度差最大为 {intake['max_mean_absolute_difference']:.3f}（0–255）。",
        f"匿名引言最短 {intake['minimum_intro_chars']:,} 字符，正文与附录文字最少 {intake['minimum_body_words']:,} 个英文词。旧字符规则提示 {intake['diagnostics']['corrupted_or_incomplete_text']} 篇，单篇特殊字符最多占 {intake['maximum_special_fraction']:.2%}。其中 {intake['hole_alerts']} 篇的缺图标记经核查是文中示例的输入占位符。{intake['diagnostics']['sparse_page']} 篇存在稀疏页，{intake['diagnostics']['no_legacy_body_boundary']} 篇旧章节分类器未识别出正文范围，可能影响引文分区统计。原生图文仍可读，未按难度替换。详见[文字诊断](audit/text-diagnostics.json)。",
        "## 4. 同批人类参照",
        "A 为主口径，将有早评的撤稿并入负类且单独分层。B 剔除全部撤稿。各篇等权，两两相关遍历不同审稿人的有序对，分半穷举平衡互补分组，奇数票取两方向。单人 AUC 每篇等概率抽一票，均分 AUC 使用合规票均值，平局按 0.5。区间按原始档次分层、以论文为单位重采样 1,999 次，报告 95% 分位区间。",
        table(["口径","票数","ρ_human","ρ_split","单人 AUC","均分 AUC"],
            [[title,s["human"][k]["votes"],*[ci(s["human"][k][x]) for x in ("rho_human","rho_split","auc_one","auc_mean")]]
            for k,title in (("A","A · 300，120 对 180"),("B","B · 240，120 对 120"))]),
        "两口径录用组相同。样本分层比例不同于全会自然分布，撤稿也可能有非质量因素。见[人类参照](human.json)。"])
    lines.append(table(["录用内比较","论文对","单人 AUC","均分 AUC"],
        [[label,g["pairs"],ci(g["auc_one"]),ci(g["auc_mean"])] for label,g in
        [("Oral + Spotlight vs Poster",s["human"]["A"]["high_poster"]),("Oral vs Poster",s["human"]["A"]["oral_poster"])]]))
    lines.extend(["## 5. V-Smart 本地计价",
        "300 × (claims-r1 + B-r1 + V1-r1) + 80 × (claims-r2 + B-r2) = 1,060 条。重跑独立编号与缓存键。V1 回执匹配情况 "+wire(bill["cache_matches"])+"。预算无缓存折扣。",
        table(["请求","条数","页图","文本 token","预计视觉","预留视觉","预计 Batch"],
        [[label,r["requests"],r["images"],f'{r["text"]:,}',f'{r["expected"]["visual"]:,}',f'{r["reserve"]["visual"]:,}',usd(r["expected"]["Batch_usd"])]
         for label,r in [*bill["by_request_type"].items(),("合计",total)]]),
        table(["情景","总输入","总输出","单条最大输入",">272k","Batch 合计","首轮 claims+B Batch / 篇","同用量 Sync / 篇"],
        [[label,f'{total[k]["input"]:,}',f'{total[k]["output"]:,}',total[k]["max_input"],total[k]["long"],usd(total[k]["Batch_usd"]),
          usd(first[k]["Batch_per_paper"],5),usd(first[k]["Sync_per_paper"],5)] for k,label in zip(billing.MODES,("预计","校准预留","压力"),strict=True)]),
        f"预计用量下没有请求超过 272,000。校准预留中有 {total['reserve']['long_papers']} 篇的 {total['reserve']['long']} 条请求跨线，压力情景有 {total['stress']['long_papers']} 篇的 {total['stress']['long']} 条跨线，均已按长上下文计入。没有裁图、换稿或分拆请求。首轮 claims + B 的预计均费接近原第 5 道门槛（Batch $0.10 / Sync $0.20）。后两档以满额输出测算，不代表实付或通过晋级。",
        f"o200k_base 逐条计本地有序报文的文本，含 schema 和页图标记。真实 claims 尚未生成，B 使用 3 个等宽两位占位符测长。按 17 篇开发实账，每个 16 × 16 像素块分别按 {b['median']:.8f}、{b['reserve_per_patch']:.2f}、{b['stage1_stress_per_patch']:.2f} token 估计，逐条向上取整。后两种情景每图另加 {b['reserve_per_page']}、每请求另加 {b['reserve_per_request']} 并打满输出。预计输出取开发实测均值向上取整 {wire(b['expected_output'])}。",
        "每百万 token 的 Batch 输入 / 输出为 $1.25 / $5。单条输入严格超过 272,000 时整条按 $2.50 / $7.50 计费。Sync 翻倍。外推不能替代服务端计数。付费前仍须另行批准硬上限，执行全量服务端计数、真实选位复算、预算熔断和金丝雀。见[详细账单](billing.json)与[逐请求测算](dry-run.jsonl.gz)。",
        "## 6. 离线复核",
        f"[单测记录](tests.json)共 {test['passed']} 项通过，产品 {test['groups']['product']}，原 Stage 3A {test['groups']['stage3a']}，本轮 {test['groups']['stage3a_v2']}。失败、错误、跳过均为 0。下列命令依赖私有缓存，不下载原稿或调用模型。",
        """~~~bash
export PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1
export PYTHONPATH="$PWD/local/reliability-audit-v1/deps:$PWD/local/history-expand/h5lib"
export TMPDIR="$PWD/local/fulltext-ruler-stage3a-v2/tmp"
.venv/bin/python -B -m pytest -p no:cacheprovider -q tests/ evaluation/fulltext_ruler/stage3/
.venv/bin/python -B -m evaluation.fulltext_ruler.stage3.v2.measure
.venv/bin/python -B -m evaluation.fulltext_ruler.stage3.v2.report
~~~""",
        "[结构化汇总](summary.json)包含锁定哈希、分档覆盖、重跑名单绑定、区间和完整费用。全部私有材料留在本地。",""])
    result="\n\n".join(lines)
    if any(not (OUT/v).is_file() for v in re.findall(r"\]\(([^)]+)\)",result)):
        raise ValueError("broken report link")
    return result


if __name__=="__main__":
    summary=make_summary()
    save("summary.json",summary)
    save("report.md",report(summary).encode())
    print(wire(dict(n=summary["eligible"],cost=summary["billing"]["design"]["expected"]["Batch_usd"],
                    tests=summary["tests"]["passed"])))

