"""Summarize only the offline inventory, coverage and immutable budget scenarios."""
from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta, timezone
import gzip
import json
from pathlib import Path
from xml.etree import ElementTree

from . import audit, billing, protocol
from .common import OUT, ROOT, digest, put, read, sha, verify_seal, wire
from .registration import registered
from .replay import POLICIES


def test_record():
    suites=[]
    for filename, scope in (("product.xml","tests/"),("stage3a.xml","evaluation/fulltext_ruler/stage3/")):
        xml=OUT/filename
        node=ElementTree.parse(xml).getroot().find("testsuite")
        counts={f:int(node.get(f)) for f in ("tests","failures","errors","skipped")}
        if not counts["tests"] or any(counts[k] for k in ("failures","errors","skipped")):
            raise ValueError("failed or incomplete tests")
        suites.append(dict(scope=scope,artifact=filename,sha256=digest(xml),time=node.get("timestamp"),**counts))
    result={"suites":suites,"passed":sum(s["tests"] for s in suites),"offline":True}
    put("tests.json",result)
    return result


def local_time(s):
    return datetime.fromisoformat(s).astimezone(timezone(timedelta(hours=8))).isoformat(timespec="milliseconds")


def validate_budget(plan, census, bill):
    ledger=OUT/"dry-run.jsonl.gz"
    if digest(ledger)!=bill["dry_run_sha256"] or bill["actual_usd"] or bill["paid_calls"] or bill["server_counts"]:
        raise ValueError("unexpected cost or altered ledger")
    amendment=read(OUT/"budget-only-100.json")
    binding=read(OUT/"budget-binding.json")
    if (binding["admission_sha256"]!=digest(OUT/"admission.json") or binding["membership_changed"] or
            binding["original_sample_sha256"]!=digest(OUT/"budget-only-100.json") or
            amendment["protocol_sha256"]!=verify_seal() or amendment["formal_repeat_ids"] is not None):
        raise ValueError("invalid sample scope")
    cases=[p for p in read(OUT/"admission.json") if p["admitted"]]
    all_ids={p["blind_id"] for p in cases}
    repeat=set(amendment["blind_ids"])
    if not repeat.issubset(all_ids) or len(repeat)!=100:
        raise ValueError("repeat mismatch")
    expected={(k,arm,"r1") for k in all_ids for arm in ("V1","B","claims")} | {
        (k,arm,"r2") for k in repeat for arm in ("B","claims")}
    with gzip.open(ledger) as f:
        data=list(map(json.loads,f))
    ordered=OUT/"ordered-v1.json.gz"
    if digest(ordered)!=bill["ordered_v1_sha256"]:
        raise ValueError("V1 control changed")
    controls=json.loads(gzip.decompress(ordered.read_bytes()))["ordered_requests"]
    if set(controls)!=all_ids:
        raise ValueError("unpaired control")
    if len(data)!=len(POLICIES)*len(expected):
        raise ValueError("projection denominator")
    for pol in POLICIES:
        rows=[d for d in data if d["policy"]==pol]
        if {(p["blind_id"],p["arm"],p["rep"]) for p in rows}!=expected:
            raise ValueError("wrong arm / round roster")
        if billing.summarize(rows,len(all_ids))!=bill["policies"][pol]:
            raise ValueError("ledger arithmetic")
        if sum(r["images"] for r in rows if r["rep"]=="r1")!=census["images_first_read"][pol]:
            raise ValueError("page inventory mismatch")
        for p in rows:
            if p["arm"]=="V1":
                raw=wire(controls[p["blind_id"]])
                if (sha(raw.encode())!=p["ordered_wire_sha256"] or
                        raw.index('"reservations_zh":')>=raw.index('"judgments":')):
                    raise ValueError("incorrect control field order")
            for mode in billing.MODES:
                v=p[mode]
                if p["text"]+v["frame"]+v["visual"]!=v["input"] or not (
                    v["Batch"]==billing.charge(plan,"Batch",v["input"],v["output"]) and
                    v["Sync"]==2*v["Batch"]):
                    raise ValueError("price drift")
    return len(expected)


def pct(x):
    return f"{100*x:.2f}%"


def generate():
    plan=registered()
    record=read(OUT/"registration.json")
    first=read(OUT/"first-open.json")
    if first["utc"]<=record["created_at"] or first["registration"]!=digest(OUT/"registration.json"):
        raise ValueError("registration chronology")
    inv=read(OUT/"inventory.json")
    census=read(OUT/"census.json")
    inv.pop("venue_year_table")
    table=census.pop("per_edition")
    if (inv["input_pdf_pages"]!=census["checked_pages"] or inv["registered"]!=census["n"]
            or census["table_sha256"]!=digest(OUT/"venue-year.csv")):
        raise ValueError("incomplete census")
    test=test_record()
    visual=audit.verify_audits()
    admissions={d["blind_id"] for d in read(OUT/"admission.json") if d["admitted"]}
    visual["admitted_in_sample"]=sum(p["blind_id"] in admissions for p in audit.draw())
    dev=read(OUT/"development-replay.json")["summary"]
    dev.update(audit.development(check=True))
    bill=read(OUT/"billing.json")
    nr=validate_budget(plan,census,bill)
    if not (bill["population"]==len(admissions)==census["eligible_for_dry_run"]):
        raise ValueError("population mismatch")
    first_read=census["images_first_read"]
    costs=bill["policies"]
    cal=bill["visual_calibration"]
    diagnostics=census["diagnostics_papers"]
    base=dev["vs_non_reference"]
    original=dev["vs_archived_all_pages"]
    authorization={"protocol_sha256":verify_seal(),"proposal_sha256":record["proposal_sha256"],
                   "registered_at":local_time(record["created_at"]),"first_opened":local_time(first["utc"]),
                   "base_commit":plan["base_commit"],"arm_b_commit":plan["arm_b_commit"],
                   "github_issue_created":False,"github_issue_note":"Public posting declined by automatic approval review. Registered privately before first open."}
    artifact_names=("protocol.lock.json","registration.json","experiment-01.md","first-open.json",
                    "identity-audit.json","inventory.json","admission.json","census.json","venue-year.csv",
                    "budget-only-100.json","budget-binding.json","billing.json","dry-run.jsonl.gz","ordered-v1.json.gz","development-replay.json",
                    "audit/visual-audit.json","audit/development-verdict.json","tests.json")
    summary={"stage":"3A","verdict":"Conditional / confirmation not identifiable",
             "reason":"The registered sample has only published papers, no reject comparisons, no presentation tiers and no version-bound early human scores.",
             "model_calls":0,"paid_usd":0,"server_input_token_calls":0,"stage3b_authorized":False,
             "policy_selected":None,"budget_cap":None,"formal_repeat_sample":None,"requests_per_scenario":nr,
             "registration":authorization,"inventory":inv,"human_references":inv["metrics"],
             "admission":census,"audit":visual,"development_native_replay":dev,
             "billing":bill,"tests":test,"venue_year_table":table,
             "integrity":{name:digest(OUT/name) for name in artifact_names},
             "study_code":{p.name:digest(p) for p in Path(__file__).parent.glob("*.py")}}
    put("summary.json",summary)
    a=authorization
    lines=[
        "# Stage 3A · 永久留出库首次盘点与原生 PDF 预算",
        "",
        "**原协议终考无法成立。** 正式清单的 600 篇均为已发表论文，拒稿 0 篇，原审采集 0 篇。"
        "没有可比较的录拒对，也没有绑定送审版本的早期评分。不能把 CCF 档次当成论文档次，或把发表结果当成人类评分。"
        "此次仅按授权完成资料体检和计价，结果归为 Conditional。没有对 Arm B 做新的效果判断。",
        "",
        f"本轮模型请求 0 条，服务端计数 0 条，实付 **$0**。可做匿名预算的材料为 **{len(admissions)}/600**，"
        f"可用于原协议人评和录拒配对终考的样本为 **0**。未批准 3B，未选择视觉策略，未设付费上限。",
        "",
        "## 1. 先登记，后开箱",
        "",
        f"- 本地 main 为 `{a['base_commit']}`，包含治理提交 `8b6cf7669562`。"
        f"历史 B 以 `{a['arm_b_commit'][:12]}` 为准，并核对当年实际发送的报文。",
        f"- [协议](protocol.lock.json) SHA-256 为 `{a['protocol_sha256']}`。"
        f"本地[第 1 号实验单](experiment-01.md)登记于 {a['registered_at']}，首次开箱记录为 {a['first_opened']}。"
        "自动审批拒绝向公开 GitHub Issue 发布具体协议、哈希、预算和 T 集安排，因缺少对该公开载荷的明确许可。"
        "私有文件及时间记录可本机核对，未获得外部时间戳。",
        "- 冻结 SELECT 1,280 → GENERAL + RISKS 5,632，gpt-6.2-sol medium。"
        "先写七维及综合分，再写风险。V1 取产品原始顺序，先写保留意见再评分，K=1，上限 4,000。主判据保持 equal。"
        "两组零样本迁移系数仅由开发主队列 99 篇得到。其余零训练、折外校准、引文口径及五道门槛见协议，开箱后未改动。",
        "- 这次的开箱已经发生。此后不得将该样本当作未见过的开发素材调参。没有生成 T 稿评分、实验标签替代值或正式重跑名单。",
        "",
        "## 2. 真实构成与人类参照",
        "",
        f"按正式清单与独立登记表匹配 600 个测试位置。{inv['n_venues']} 个会议系列、{inv['n_venue_year']} 个会议届次，"
        "其中 488 届各 1 篇、45 届各 2 篇、6 届各 3 篇、1 届 4 篇。10 个方向各 60 篇。"
        "545 份作者预印本、55 份发表版，均为原生 PDF。不能由来源版本推定它们就是早期送审版本。",
        "",
        "| 年份 | CCF A | CCF B | CCF C | 目录外 | 已发表 | 拒稿 | ≥2 票版本绑定早评 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for year,row in inv["strata"].items():
        lines.append(f"| {year} | {row['A']} | {row['B']} | {row['C']} | {row['outside']} | {sum(row.values())} | 0 | 0 |")
    lines.extend([
        "| 合计 | 150 | 150 | 150 | 150 | 600 | 0 | 0 |","",
        "逐届详情见 [540 行交叉表](venue-year.csv) 与 [summary.json](summary.json) 的 venue_year_table。"
        "贡献类型和 Oral / Spotlight / Poster 未登记。CSV 空值与 JSON null 均表示无法估计。"
        "各届及届内合并均无可比对，故 ρ_human、ρ_split、单人 AUC、人类均分 AUC、高档对 Poster AUC 全部无法计算。"
        "没有有效分母，也无法构造原协议的全分母 AUC 界或有意义的置信区间。",
        "",
        "### 稿件族互斥",
        "",
        f"600 份 PDF 与 600 份引言逐一通过哈希校验，重建稿件族 {inv['families']} 个。"
        "复用历史稿件族连通分量、16 词片段、作者与标题相似判断，补查归一化题名、别名、论坛号、arXiv、DOI、"
        f"DBLP 及 PDF 和引言摘要值。另查历史排除表 {inv['total_older_screened_titles']} 个题名哈希。"
        "各池允许相互重叠，分母不可相加。","",
        "| 对照池 | 稿件数 | 可比 PDF 哈希 | 可查作者 | 观察到的重合 |","|---|---:|---:|---:|---:|"])
    for role,x in inv["reference_coverage"].items():
        lines.append(f"| {role} | {x['papers']} | {x['pdf_digests']} | {x['named_authors']} | {x['hits']} |")
    lines.extend([
        "",f"身份隔离 {inv['identity_quarantined']} 篇。T 侧有论坛号 {inv['t_forums']}/600、arXiv ID {inv['t_arxiv']}/600、"
        f"DOI {inv['t_doi']}/600。当前未见交集。论坛号缺失的 598 篇没有直接做 ID 比对的条件，"
        "改名、无公共标识或缺少原 PDF 的跨版本重合仍可能漏检。详见 [逐篇身份核查](identity-audit.json)。",
        "",
        "## 3. PDF 准入和去敏",
        "",
        f"全部 {census['checked_pages']:,} 页都读取原生层并做 140 dpi 光学识别。基于 Stage 1 的原文遮盖、"
        "身份规则、引言分块和 150 dpi 高清 JPEG 处理。公开稿另去除封面、署名、页眉、院系、联系信息、"
        "致谢、出版声明、预印本边注和已识别水印。双栏按阅读顺序区分正文、参考文献和附录，"
        "混合页保留科学内容，单列遮盖区。原 PDF 未重写。",
        "",
        f"匿名预算准入 {len(admissions)} 篇，拦截 {census['held']} 篇。"
        "一篇在作者贡献段仍有姓名，原生文本和光学层同时命中。另一篇引言中的署名和单位脚注跨行，仍可识别作者。"
        "两篇均未进入报文或重跑名单。逐篇见 [准入表](admission.json)。"
        "标题、联系方式及归属另在最终文字上扫描。光学层曾把公式误认作邮箱，复看对应首页与公式页，并重新识别全部 11 张匿名图后排除该误报。"
        "对原文仍可阅读且有高清图像佐证的特殊字符、稀疏页只记诊断，不按论文难度删稿。",
        "",
        f"- 进入三种方案前的页别计数为 {wire(census['roles'])}。正文和附录的编号文字保持相同，"
        "排版附件、单纯致谢与纯参考文献页不进入匿名科学内容。",
        f"- 旧字符质量规则提示 {diagnostics.get('corrupted_or_incomplete_text',0)} 篇，"
        f"稀疏页提示 {diagnostics.get('sparse_pages',0)} 篇，老版章节定位没有识别出正文块 {diagnostics.get('no_legacy_body_boundary',0)} 篇。"
        "这是后续引文核验的覆盖风险，未将其改成人工合格的引用。"
        f"最短正文及附录含 {census['minimum_body_words']:,} 个英文词，最短匿名引言 {census['minimum_intro_chars']:,} 字符。",
        f"- 以第二种引擎对照 {len(read(OUT/'renderer-crosscheck.json'))} 个报告警告或旋转的页面，"
        f"其中 {census['diagnostics_counts'].get('second_renderer',0)} 张保留页另做渲染和光学复核。"
        f"按图像哈希去掉重复出版社水印 {diagnostics.get('publisher_watermark_removed',0)} 篇。"
        f"旋转页的遮盖框同步旋转 {census['diagnostics_counts'].get('rotated_page',0)} 页。",
        f"- [固定抽查表](audit/visual-audit.json) 按年份 × CCF 每格 2 篇，{visual['n']} 篇的匿名首页和正文共 {visual['pages']} 页。"
        f"实际查看渲染图，配合两层文字核查。检查过程中发现 {visual['initial_findings']} 项泄漏。"
        "第 19 篇首页脚注的 Version of Record 与会议缩写仍可辨认。另在固定样本外发现出版许可页脚和自述已有会议版的文字。"
        "已补充出版痕迹遮盖规则，"
        "对全库重新处理，受影响的页图重新目视核验，未替换样本。此项属于去敏修复，未改动提示词、权重或评判阈值。"
        f"最终抽查稿残留泄漏 {visual['leaks']} 项。"
        "抽查不能证明其他页面无泄漏，方法名、特殊数据集或方法图仍可能使模型认出论文。认出即弃权仍为硬规则。",
        "",
        "## 4. 三种视觉策略与完整预算",
        "",
        f"按用户确认的预算修订，暂取 [100 篇](budget-only-100.json)，使用协议种子和独立用途标签，"
        f"按年份 × CCF 至少一篇再按余数分配。各层数量为 {wire(bill['amendment'])}。"
        "原登记的届次 × 录拒重跑无法抽取。本名单只用于预算，不能作为 K=2 正式确认样本。"
        "扩展出版脚注遮盖后已重新计数，原预算名单未改，见[最终材料绑定](budget-binding.json)。",
        "",
        f"每个方案按 {len(admissions)} × (claims-r1 + B-r1 + V1-r1) + 100 × (claims-r2 + B-r2) 计 **{nr:,} 条**。"
        "三种情景互斥。检查当前和旧产品缓存中的精确请求指纹及原答顺序，"
        f"完全匹配 {bill['cache_matches'].get('matching',0)} 篇，未找到 {bill['cache_matches'].get('absent',0)} 篇。"
        "本地有序 V1 对照包由冻结产品函数生成，逐条重验顺序和哈希。"
        "保守计入全部 V1 请求，不复用历史错序回执。","",
        "| 策略 | 首轮图数 | 含重跑图数 | 文本 token | 预计视觉 | 预留视觉 | 预计总输入 | 校准预留总输入 | >272k 预计 / 预留 / 压力 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|"])
    for name,value in costs.items():
        cost=value["design"]
        e,r,s=[cost[m] for m in billing.MODES]
        lines.append(f"| {name} | {first_read[name]:,} | {cost['images']:,} | {cost['text']:,} | {e['visual']:,} | "
                     f"{r['visual']:,} | {e['input']:,} | {r['input']:,} | {e['long']} / {r['long']} / {s['long']} |")
    lines.extend(["","| 策略 | Batch 预计 | 校准上界 | 压力值 | 首轮 B 含 claims，Batch / 篇 | 首轮 B 含 claims，Sync / 篇 | 全设计摊销 Sync / 篇 |",
                  "|---|---:|---:|---:|---:|---:|---:|"])
    for name,v in costs.items():
        e,r,s=[v["design"][m] for m in billing.MODES]
        first=v["first_read_claims_and_B"]["expected"]
        lines.append(f"| {name} | ${e['Batch_usd']:.4f} | ${r['Batch_usd']:.4f} | ${s['Batch_usd']:.4f} | "
                     f"${first['Batch_per_paper']:.5f} | ${first['Sync_per_paper']:.5f} | ${e['Sync_all_in_per_paper']:.5f} |")
    lines.extend(["","**计数口径**","",
        "- V-All 保留非纯文献的科学页，V-Smart 保留全部主文图像及检测到嵌图、矢量图、表格、题注或不确定图形的附录，"
        "V-MainOnly 仅保留主文图像。三者主文和附录编号文字相同。图像标记的数量不同，文字 token 总数因此略有变化。",
        "- 用本地 o200k_base 逐条计数有序请求体，包含提示词、schema、正文和页图标记，排除图像字节。"
        "三个固定宽度的两位选位只用于测长，已检验 00–99 的计数一致。没有执行 claims，未伪造真实选位或生成可上传的 Batch。",
        f"- 从 17 张开发 B 首读回执的实际输入减去对应文本，再除以各页 16 × 16 像素块数之和。"
        f"中位数 {cal['median']:.8f}，最大 {cal['max']:.8f}。预计视觉按中位数逐条向上取整；"
        f"预留按 {cal['reserve_per_patch']:.2f}/块，压力按 {cal['stage1_stress_per_patch']:.2f}/块。两种保守情景均另加 256/图、512/请求和满额输出。",
        f"- 预计输出采用开发原生 PDF 同臂均值向上取整 {wire(cal['expected_output'])}。"
        "V1 的历史输出只用于估计长度。按锁定美元费率，每百万 token 的 Batch 输入 / 输出为 $1.25 / $5，"
        "单条输入严格超过 272,000 时按 $2.50 / $7.50 重新计算整条，Sync 各为两倍。无缓存折扣。",
        "- 校准上界是历史样本外推，无法保证实际不超。若后续另有付费授权，仍需完整的服务端精确计数、真实选位重计、"
        "硬预算熔断及 10 篇金丝雀。当前数据不支持原确认实验，无论哪种策略都不能补足人评与拒稿。"
        "完整分项见 [billing.json](billing.json) 和 [逐请求测算](dry-run.jsonl.gz)。","",
        "### 已有 17 篇原生 PDF 的无调用回放","",
        f"核对历史图片与报文哈希。原来确实发送了 {original['base_images']} 页，含纯参考文献。"
        f"按本轮 V-All 定义只保留 {base['base_images']} 页，V-Smart 保留 {base['smart_images']} 页。"
        f"相对本轮 V-All，平均每篇省 {base['mean_images_saved']:.2f} 页，输入逐篇平均下降 {pct(base['mean_fraction_saved'])}，"
        f"合计输入下降 {pct(base['pooled_fraction_saved'])}。相对历史实发，平均省 {original['mean_images_saved']:.2f} 页，"
        f"逐篇平均下降 {pct(original['mean_fraction_saved'])}。按各篇历史实测残差折算，未获得策略切换后的新服务端回执。",
        "",
        f"{dev['scored']}/17 篇有评分，核对 {dev['citations']} 条引文。全部 {dev['reviewed_omissions']} 张省略图均经目视检查。"
        f"{dev['omitted_anchors']} 条锚点落在 {dev['reviewed_pages_with_block_citations']} 张省略图的正文或推导上，文字仍在。"
        f"未发现实际引用的附录图表被省略。省下的公式页可能影响视觉理解，不能据此推断新评分等价。"
        "详见 [逐篇回放](development-replay.json) 及 [图表核查](audit/development-verdict.json)。","",
        "## 5. 复核与边界","",
        f"离线测试通过 {test['passed']} 项，产品 {test['suites'][0]['tests']} 项，Stage 3A {test['suites'][1]['tests']} 项。"
        "失败、错误、跳过均为 0。见 [单测记录](tests.json)。","",
        "本机私有材料和已安装依赖齐全时，从仓库根目录运行以下命令。复算会核验现有锁和手工抽查记录，不会重开实验、改写协议或发送请求。",
        "",
        "~~~bash","export PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1",
        'export PYTHONPATH="$PWD/local/reliability-audit-v1/deps:$PWD/local/history-expand/h5lib"',
        ".venv/bin/python -B -m evaluation.fulltext_ruler.stage3 verify",
        ".venv/bin/python -B -m evaluation.fulltext_ruler.stage3 replay",
        ".venv/bin/python -B -m pytest -p no:cacheprovider -q tests/ evaluation/fulltext_ruler/stage3/","~~~","",
        "摘要含各文件 SHA-256、540 届明细和各臂账单。私有材料全部留在被 Git 忽略的本地输出目录，"
        "没有上传论文或模型输入。"])
    put("report.md",("\n".join(lines)+"\n").replace("\\$","$").encode())
    print(wire({"admitted":len(admissions),"visual":visual,"offline_tests":test["passed"],
                "costs":{s:[v["design"][m]["Batch_usd"] for m in billing.MODES] for s,v in costs.items()}}))


if __name__=="__main__":
    generate()
