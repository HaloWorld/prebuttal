"""Render a single decision, displaying both locked populations independently."""
from .metrics import METRICS
from .base import orig

LABELS={"A":"A · 全跨度 300 篇，120 录对 120 拒和 60 撤",
        "B":"B · 非撤稿 240 篇，120 录对 120 拒"}


def num(x,d=3):
    return "—" if x is None else f"{float(x):.{d}f}"


def pct(x):
    return "—" if x is None else f"{100*x:.2f}%"


def ci(m):
    if not m or m["value"] is None:return "—"
    if not m["ci95"]:return num(m["value"])
    a,b=m["ci95"]
    return f"{num(m['value'])} [{num(a)}, {num(b)}]"


def table(cols,rows):
    def line(row):return "| "+" | ".join(str(x) for x in row)+" |"
    return "\n".join([line(cols),line(["---"]+["---:"]*(len(cols)-1)),*map(line,rows)])


def gate_rows(ev):
    out=[]
    for idx,threshold in enumerate([
        "equal 相对 V1 的 Δρ_mean、ΔAUC 双侧 95% 区间下界均 >0",
        "ρ_one ≥0.85×人类两两，且 AUC ≥0.72 或 ≥单人 AUC−0.10",
        "跳分上限 ≤5%，半宽 <0.50，IQR ≥0.70，众数占比 <25%",
        "两轮合并空白折叠引文 ≥95%，全部请求零截断",
        "首轮 claims+B 均费 Batch ≤$0.10 且 Sync ≤$0.20"]):
        data=[idx+1,threshold]
        for label in "AB":
            row=ev[label]["gates"]["rows"][idx]
            v=row["values"]
            if idx==0:observed=f"{num(v['rho_lo'],5)} / {num(v['auc_lo'],5)}"
            elif idx==1:observed=(f"ρ {num(v['rho_one'])}（线 {num(v['min_rho'])}），"
                                  f"AUC {num(v['auc'])}（线 {num(v['min_auc'])}）")
            elif idx==2:observed=" / ".join([pct(v["upper"]),num(v["halfwidth95"]),num(v["iqr"]),pct(v["mode"])])
            elif idx==3:observed=f"{pct(v['folded'])} / {v['truncations']} 条"
            else:observed=f"\u0024{num(v['batch'],5)} / \u0024{num(v['sync'],5)}"
            data.extend([observed,row["state"]])
        out.append(data)
    return table(["关","冻结条件","A 实测","A","B 实测","B"],out)


def score_tables(e,h):
    def metrics(row):return [ci(row[k]) for k in METRICS]
    lines=[table(["人类对照","票数","ρ_split","ρ_human","单人 AUC","均分 AUC","高档 / Poster","Oral / Poster"],
        [[h["n"],h["votes"],ci(h["rho_split"]),ci(h["rho_human"]),ci(h["auc_one"]),ci(h["auc_mean"]),
        ci(h["high_poster"]["auc_one"])+" / "+num(h["high_poster"]["auc_mean"]["value"]),
        ci(h["oral_poster"]["auc_one"])+" / "+num(h["oral_poster"]["auc_mean"]["value"])]]),
        table(["读数","有效","ρ_mean","ρ_one","录拒 AUC","全分母界","高档 vs Poster","Oral vs Poster"],
        [[m,x["n"],*metrics(x)[:3],num(x["bounds"]["lower"])+"–"+num(x["bounds"]["upper"]),*metrics(x)[3:]]
         for m,x in e["scores"].items()]),
        "同篇配对差采用 B 减有序 V1 的方向。只有区间整体高于零才支持改善。",
        table(["读数","同篇数","Δρ_mean","Δρ_one","ΔAUC","Δ高档 AUC","ΔOral AUC"],
            [[m,x["n"],*metrics(x)] for m,x in e["paired"].items()])]
    one=e["scores"]["equal"]["rho_one"]["value"]
    if one is not None:
        lines.append(f"本队列 equal 对单票的 ρ 为 {num(one)}，与本批人类两两 ρ 相差 {num(one-h['rho_human']['value'])}。"
          "外部 0.42 对 0.41 是委托方提供的 Stanford 参照，样本、送审版本与计票权重未统一，不能据此宣称跨研究胜负。")
    return lines


def accounting(e):
    b=e["billing"]
    all_=b["all"]
    q=b["first_read"]
    def row(k,r):
        return [k,r["registered"],r["submitted"],r["completed"],r["claims_ready"],r["valid"],r["incomplete"],
            str(r["recognized"])+" / "+pct(r["recognized_fraction"]),r["insufficient"],r["unreadable"],
            r["other_missing"],r["long"],num(r["batch_usd"],5),num(r["latency_seconds"].get("median")),num(r["latency_seconds"].get("p90"))]
    header=["范围","登记","提交","完成","选位","有效评分","截断","认出 / 登记","不足","不可读","其他缺测",">272k","Batch $","P50 秒","P90 秒"]
    lines=[f"首轮 claims+B 计 {num(q['batch_usd'],5)} 美元。按 {q['n']} 篇分摊，Batch {num(q['batch_per_paper'],6)} 美元，Sync {num(q['sync_per_paper'],6)} 美元。"
        f"实际输入 {all_['input_tokens']:,}，输出 {all_['output_tokens']:,} token。与计数接口存在差异的请求共 {all_['counted_differences']} 条。",
        table(header,[row("合计",all_),*[row(k,v) for k,v in b["by_arm"].items()],*[row(k,v) for k,v in b["by_tier"].items()]]),
        "其他缺测包含证据不足、不可读、上游弃权导致的未提交与校验失败，不含直接认出及截断。延迟用响应完成时刻减创建时刻，排队与上传时间未计入。",
        table(["档次","请求","登记","提交","完成","选位","计分","截断","认出","其他缺测"],
        [[t,k,v["registered"],v["submitted"],v["completed"],v["claims_ready"],v["valid"],v["incomplete"],v["recognized"],v["other_missing"]]
        for t in b["by_tier"] for k,a in b["by_arm"].items() for v in [a["tier"][t]]])]
    return lines


def stability(e):
    def row(name,v):
        if not v["n"]:return [name,"0/"+str(v["target"])]+["—"]*11
        jump=v["jump_ge_1"]
        return [name,str(v["n"])+"/"+str(v["target"]),ci(v["mpad"]),str(jump["count"])+" / "+pct(jump["fraction"]),
            pct(v["cp_upper"]),pct(v["jump_ge_0_5"]["fraction"]),ci(v["sem"]),num(v["halfwidth95"]),num(v["icc_1_1"]),
            ci(v["rho"]),ci(v["k2_minus_k1"]["rho_mean"]),ci(v["k2_minus_k1"]["auc"]),pct(v["worst_jump"])+" / "+pct(v["worst_cp_upper"])]
    return [table(["读数","配对","MPAD","跳 ≥1","单侧上限","跳 ≥0.5","SEM","95% 半宽","ICC(1,1)","重跑 ρ","K2−K1 Δρ_mean","K2−K1 ΔAUC","缺测全跳 / 上限"],
        [row(k,x) for k,x in e["stability"].items()]),
        "K2 用两轮均值，K1 为相同配对论文的首轮。SEM 为两次差值平方均值除以 2 后开根，半宽为 1.96 SEM。跳分用单侧 Clopper–Pearson 95% 精确上限。最后一列把缺失的配对全部算跳分，单独报告敏感性。"]


def calibration(e,old):
    d=e["diagnostics"]
    fields=d["columns"]
    lines=[table(["首轮","有效","均值","SD","IQR","众数占比","对人类均分 ρ",*d["order"],"单调"],
        [[k,m["n"],num(m["mean"]),num(m["sd"]),num(m["iqr"]),pct(m["modal_share"]),ci(v["rho"]),
          *[num(x) for x in v["means"].values()],{True:"是",False:"否",None:"—"}[v["monotone"]]]
         for k,v in fields.items() for m in [v["distribution"]]]),
        table(["风险","none","minor","major","uncertain"],[[k,*[v.get(s,0) for s in ("none","minor","major","uncertain")]]
            for k,v in d["risk_counts"].items()]),
        "各分数检查从高档到低档是否非递增，风险严重度检查非递减。风险编码 0 / 1 / 2，uncertain 单列并从单轴均值与相关中排除。按原始精度算总体 SD、IQR 和众数占比。"]
    records=[]
    for field in ("claim_support","experimental_soundness","clarity"):
        prev=old["Poster"]["means"][field]-old["Reject"]["means"][field]
        vals=fields[field]["means"]
        delta=vals["Poster"]-vals["Reject"] if None not in (vals["Poster"],vals["Reject"]) else None
        records.append([field,num(prev),num(delta),"—" if delta is None else "仍倒挂" if delta<0 else "持平" if delta==0 else "已转正"])
    lines.extend(["对照历史原生 PDF 13 篇（5 Poster、8 Reject），同样比较 Poster 减 Reject。这里只判断均值方向。",
        table(["维度","旧 13 篇均值差","终考均值差","方向"],records)])
    return lines


def citations(e):
    return [table(["轮次","评分稿","引文数","原样唯一","折叠空白唯一","全篇块内全中","全篇严格通过"],
        [[k,x["n"],x["quotes"],*[str(x[f]["count"])+" / "+pct(x[f]["fraction"]) for f in ("raw","folded","all_exact","strict")]]
         for k,x in e["audit"].items()]),
        "严格子集要求每条引文都在指定块内原样精确唯一，并位于主体或附录。主表保留评分合法但引文未全中的论文。下表最后两列将未评分稿置于该方法已评分稿的中位数，仅检验缺测影响。",
        table(["读数","严格 N","严格 ρ_mean","严格 ρ_one","严格 AUC","补中位数 ρ_mean","补中位数 ρ_one"],
         [[m,v["n"] if v else "—",*[ci(v[k]) if v else "—" for k in ("rho_mean","rho_one","auc")],
           num((x or {}).get("rho_mean")),num((x or {}).get("rho_one"))]
          for m,x in e["missing_median"].items() for v in [e["strict_sensitivity"].get(m)]])]


def render(ev,summary,bill):
    a,b=ev["A"],ev["B"]
    s=summary
    all_=bill["all"]
    verdict=s["verdict"]
    decision={"Pass":"满足五道门槛。","Fail":"未达到全部预注册门槛，按负结果归档。","Conditional":"存在无法判定的门槛，暂不晋级。"}[verdict]
    rows=["# Stage 3B · ICLR 2025 原生 PDF 终考",
       f"**正式裁决 {verdict}。** {decision} 口径 A 是主裁决，口径 B 是剔除撤稿的敏感性分析，结果为 {b['gates']['verdict']}。二者共用同一批回执，费用不可相加。",
       gate_rows(ev),
       "仅首轮七维等权分进入主裁决。五道门槛全部满足才晋级。第 3 关按已批准的 80 篇正式判定，口径 B 的 64 篇配对只作敏感性对照。第 4 关按确认合并两轮 B 的逐条引文，并核对本口径全部请求有无截断。",
       "## 执行与对账",
       f"登记 1,060 条，提交 {all_['submitted']} 条，完成 {all_['completed']} 条。{len(bill['jobs'])} 个 Batch，"
       f"费用按官方逐条用量结算为 **{num(bill['spent_batch_usd'],6)} 美元**，硬上限 65 美元，未决 {bill['unresolved']} 条。"
       f"首次精确预检满额 {bill['preflight_ceiling']} 美元，绑定真实选位后已花加预留 {bill['after_binding']} 美元。"
       f"共有 {all_['long']} 条实际输入严格超过 272,000 token。",
       f"首批 380 条 claims 全部完成。按冻结协议，{all_['skipped']} 条对应 B 因上游认出弃权未提交，首轮 {a['billing']['by_arm']['B-r1']['skipped']} 条、重跑 {a['billing']['by_arm']['B-r2']['skipped']} 条。上游缺测未重复计作 B 直接认出，所有论文都保留在原分母。"
       f"免费计数先核对全部 1,060 条（B 按冻结占位符），后对 {380-all_['skipped']} 条真实选位 B 逐条重计。300 条 V1 报文逐字节不变，依原哈希核对精确计数。",
       "按普通、缓存命中、缓存写入、输出分别计价，常规 Batch 为每百万 1 / 0.05 / 1.25 / 5 美元，长上下文为 2 / 0.10 / 2.50 / 7.50 美元。Sync 折算翻倍。实付按提供方回执用量与锁定价格逐笔计算，不含账户层面的税费、赠金和其他项目。",
       f"金丝雀逐字命中 {bill['canary']['exact']}/{bill['canary']['quotes']}，认出 {bill['canary']['B_recognized']}/10。"
       f"顺序检查 B {bill['canary']['order_passed']['B']}/10，V1 {bill['canary']['order_passed']['V1']}/10。"
       "完整记录见[金丝雀](canary.json)与[逐笔账单](billing-reconciliation.json)。",
       "## 统计口径",
       "使用同一批论文的答辩前人评，每篇等权，单票等概率。报告 Spearman 中秩相关和同届 AUC，平局计半。高档为 Oral 与 Spotlight。录拒全分母界把未评分造成的所有缺失录拒对分别计 0 或 1。"
       "区间在各表可用论文上按原始档次分层，以论文为单位成簇重采样 1,999 次，报告 95% 分位区间。两臂配对比较共用相同样本和权重。"
       "样本按档次定额抽取，不代表全会议的自然比例。撤稿可能有非质量原因。原生 arXiv v1 早于初审，不能证明与 OpenReview 送审文件逐字节相同。",
       "有序 V1 保留原始生成顺序，按产品原规则核验选句、半分及证据后将四项相加。B 沿用 medium，主张选位来自同篇同轮。原始短引逐字检查，诊断只折叠 Unicode 空白，不做 NFKC。"
       "七维等权、两种比较风险扣分和直接综合分均未训练。ridge_a1 和 ridge_plus_risks_a20 仅应用 99 篇开发稿的冻结系数。"
       "OOF 严格按各自人群用原 fold_map 五折，按届次和二元决定分层。没有预先登记的稿型，统一为 unknown。仅训练折首轮数据用于插补、标准化和拟合。区间基于固定折外预测，不含重新训练波动。"]
    for title,func in [("完成率与费用",lambda x,i:accounting(x)),("人类参照、主次成绩与配对差",lambda x,i:score_tables(x,ev["human"][i])),
            ("独立重跑",lambda x,i:stability(x)),("维度、风险与档次",lambda x,i:calibration(x,ev["historical_13"])),
            ("引文与缺测敏感性",lambda x,i:citations(x))]:
        rows.append("## "+title)
        for i in "AB":rows.extend(["### "+LABELS[i],*func(ev[i],i)])
    v=summary["verification"]
    t=summary["tests"]
    rows.extend(["## 冻结与独立验证",
        table(["原件","SHA-256"],[[name,val] for name,val in s["pins"].items()]),
        f"离线单测 {t['passed']} 项通过，包含产品 {t['groups']['product']} 项。独立复核 {v['receipts']} 条官方回执，"
        f"{v['official_batch_aggregate_checks']} 个服务端批次汇总、{v['metric_tables']} 组核心成绩、配对点差、主判据配对区间及 {v['verified_quotes']} 条引文。"
        "本次仅执行一轮正式终考。未重新付费补跑、选择性剔除或更改晋级尺度。",
        "[汇总](summary.json) · [全量评测](evaluation.json) · [离线复核](verification.json) · [单测](tests.json) · [执行登记](execution.lock.json)",""])
    return "\n\n".join(rows)

