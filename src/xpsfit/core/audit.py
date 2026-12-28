"""Comprehensive fit audit: physics + literature + statistics.

A flat residual is NECESSARY but not SUFFICIENT — a fit can match the data
perfectly and still be chemically wrong. This audit checks what an
experienced reviewer would (criteria follow Biesinger 2011 and the
Baer 2019 reporting guidelines):

- FWHM sanity (noise-fitting, blown-up widths, parameters stuck at bounds)
- Binding energies vs the reference DB (is each component a known state?)
- Spin-orbit doublet integrity (partner present? splitting/ratio vs theory)
- Lineshape (metallic states need asymmetry; symmetric GL inflates oxides)
- Expected satellites (Cu(II)/Co(II)/Ni(II)... 'satellite' hints in the DB)
- Overfit signals (near-coincident peaks, <1% components, zero areas)
- Charge reference (C 1s C-C on 284.8)
- Residual statistics (band-passed z-score + trial-peak dBIC) — one item only

Severities: "bad" (must fix) > "warn" (check) > "ok" (passed) > "info".
"""
from __future__ import annotations

import re
from dataclasses import dataclass

import numpy as np

from .. import refdb
from ..i18n import t
from ..refdb import guess_element_orbital
from . import diagnose, fitting
from .spectrum import Peak, Region

SAT_WORDS = ("sat", "shake", "plasmon", "multiplet", "loss", "candidate", "후보", "위성", "卫星", "候选")
FWHM_MIN, FWHM_MAX = 0.35, 3.0
DB_MATCH_TOL = 0.5  # eV beyond the literature range before we complain


@dataclass
class Finding:
    severity: str  # "bad" | "warn" | "ok" | "info"
    topic: str
    message: str


@dataclass
class AuditReport:
    findings: list[Finding]
    diagnosis: "diagnose.Diagnosis | None" = None

    def counts(self) -> tuple[int, int, int]:
        bad = sum(1 for f in self.findings if f.severity == "bad")
        warn = sum(1 for f in self.findings if f.severity == "warn")
        ok = sum(1 for f in self.findings if f.severity == "ok")
        return bad, warn, ok


def _is_satellite_like(p: Peak) -> bool:
    if getattr(p, "kind", "single") == "satellite":
        return True
    lab = (p.label or "").lower()
    return any(w in lab for w in SAT_WORDS)


def _at_bound(value: float, lo: float, hi: float) -> str | None:
    span = max(hi - lo, 1e-9)
    if np.isfinite(lo) and abs(value - lo) < 0.02 * span:
        return t("lower bound", "하한", "下限")
    if np.isfinite(hi) and abs(value - hi) < 0.02 * span:
        return t("upper bound", "상한", "上限")
    return None


def _label(p: Peak, i: int) -> str:
    return p.label or f"Peak {i + 1}"


def audit(region: Region) -> AuditReport:
    if not region.peaks:
        return AuditReport([Finding(
            "info", t("Model", "모델", "模型"),
            t("No peaks — build and fit a model before running the audit.",
              "피크가 없습니다 — 모델을 만들고 fitting한 뒤 진단하세요.",
              "尚无峰 — 请先建立并拟合模型，再运行审核。"))])

    out: list[Finding] = []
    peaks = region.peaks
    i1, i2 = region.crop_indices()
    wlo, whi = float(region.x[i1]), float(region.x[i2])
    fractions = fitting.area_fractions(region)
    hit = guess_element_orbital(region.name)
    orb_info = refdb.elements()[hit[0]][hit[1]] if hit else None

    # ---------- per-peak: FWHM / bounds / area ----------
    for i, p in enumerate(peaks):
        name = _label(p, i)
        f = p.fwhm.value
        if f < FWHM_MIN:
            out.append(Finding("bad", "FWHM", t(
                f"{name}: FWHM {f:.2f} eV — physically too narrow; it may be fitting a noise spike (consider removing it).",
                f"{name}: FWHM {f:.2f} eV — 비물리적으로 좁습니다. 노이즈 스파이크를 피팅했을 가능성 (제거 권장).",
                f"{name}：FWHM {f:.2f} eV — 窄得不符合物理规律，可能拟合了噪声尖峰（建议移除）。")))
        elif f > FWHM_MAX and not _is_satellite_like(p):
            out.append(Finding("warn", "FWHM", t(
                f"{name}: FWHM {f:.2f} eV — too broad for a single chemical state. "
                "Label it if it represents multiple states, a satellite, or a multiplet.",
                f"{name}: FWHM {f:.2f} eV — 단일 화학종으로 보기엔 넓습니다. "
                f"여러 상태의 합이거나 satellite/multiplet라면 라벨에 표기하세요.",
                f"{name}：FWHM {f:.2f} eV — 对单一化学态而言过宽。"
                "若代表多种状态、卫星峰或多重态，请在标签中注明。")))
        if p.area.value <= 0.0 or (i < len(fractions) and fractions[i] < 0.01):
            out.append(Finding("bad", t("Area", "면적", "面积"), t(
                f"{name}: area is zero — this component contributes nothing. Remove it or change its initial values and refit.",
                f"{name}: 면적이 0입니다 — 기여 없는 성분. 제거하거나 초기값을 바꿔 다시 fitting하세요.",
                f"{name}：面积为零 — 该组分没有贡献。请移除它，或更改初始值后重新拟合。")))
        elif i < len(fractions) and fractions[i] < 1.0:
            out.append(Finding("warn", t("Area", "면적", "面积"), t(
                f"{name}: contribution {fractions[i]:.1f}% — below 1%; this may be overfitting without chemical justification.",
                f"{name}: 기여 {fractions[i]:.1f}% — 1% 미만. 화학적 근거가 없으면 과적합일 수 있습니다.",
                f"{name}：贡献为 {fractions[i]:.1f}% — 低于 1%；若无化学依据，可能属于过拟合。")))
        if p.center.expr is None:
            b = _at_bound(p.center.value, p.center.min, p.center.max)
            if b:
                out.append(Finding("warn", t("Bounds", "경계", "边界"), t(
                    f"{name}: center {p.center.value:.2f} eV is at the {b} — the optimum may be outside the range; widen it or review the model.",
                    f"{name}: center {p.center.value:.2f} eV가 허용 범위 {b}에 붙었습니다 — "
                    f"최적값이 범위 밖일 수 있으니 범위를 넓히거나 모델을 재검토하세요.",
                    f"{name}：中心 {p.center.value:.2f} eV 已到达允许范围的{b} — 最优值可能在范围之外，请扩大范围或检查模型。")))
        if p.fwhm.expr is None and p.fwhm.vary:
            b = _at_bound(p.fwhm.value, p.fwhm.min, p.fwhm.max)
            if b:
                out.append(Finding("warn", t("Bounds", "경계", "边界"), t(
                    f"{name}: FWHM is at the {b} ({p.fwhm.value:.2f} eV).",
                    f"{name}: FWHM이 허용 범위 {b}({p.fwhm.value:.2f} eV)에 붙었습니다.",
                    f"{name}：FWHM 已到达范围{b}（{p.fwhm.value:.2f} eV）。")))

    # ---------- overlap (overfit) ----------
    free_idx = [i for i, p in enumerate(peaks) if p.center.expr is None]
    for a in range(len(free_idx)):
        for b in range(a + 1, len(free_idx)):
            i, j = free_idx[a], free_idx[b]
            dc = abs(peaks[i].center.value - peaks[j].center.value)
            if dc < 0.4:
                out.append(Finding("warn", t("Overfit", "과적합", "过拟合"), t(
                    f"{_label(peaks[i], i)} ↔ {_label(peaks[j], j)} are only {dc:.2f} eV apart — "
                    "they may represent the same component; consider combining them.",
                    f"{_label(peaks[i], i)} ↔ {_label(peaks[j], j)} 간격이 {dc:.2f} eV — "
                    f"사실상 같은 성분일 수 있습니다. 하나로 합치는 것을 검토하세요.",
                    f"{_label(peaks[i], i)} ↔ {_label(peaks[j], j)} 间距仅 {dc:.2f} eV — "
                    "可能实际代表同一组分，可考虑合并。")))

    # ---------- reference DB ----------
    if orb_info is None:
        out.append(Finding("info", t("Reference", "레퍼런스", "参考数据库"), t(
            "Could not recognize an element/orbital from the region name, so literature comparison was skipped — "
            "use a name like 'Ni 2p' to enable the DB check.",
            "Region 이름에서 원소/오비탈을 인식하지 못해 문헌 대조를 건너뜁니다 — "
            "이름을 'Ni 2p'처럼 지으면 DB 검사가 활성화됩니다.",
            "无法从区域名称识别元素/轨道，因此跳过文献对比 — "
            "将区域命名为“Ni 2p”之类的格式即可启用数据库检查。")))
    else:
        el, orb = hit
        states = orb_info["states"]
        for i, p in enumerate(peaks):
            if _is_satellite_like(p) or p.center.expr is not None:
                continue
            c = p.center.value
            best, best_d = None, float("inf")
            for st in states:
                lo, hi_ = st.get("range", [st["be_eV"] - 0.3, st["be_eV"] + 0.3])
                d = 0.0 if lo <= c <= hi_ else min(abs(c - lo), abs(c - hi_))
                if d < best_d:
                    best, best_d = st, d
            if best_d == 0.0:
                msg = t(f"{_label(p, i)} ({c:.2f} eV) ↔ {best['state']} matches the literature range",
                        f"{_label(p, i)} ({c:.2f} eV) ↔ {best['state']} 문헌 범위와 일치",
                        f"{_label(p, i)} ({c:.2f} eV) ↔ {best['state']} 符合文献范围")
                if best.get("lineshape_hint"):
                    msg += t(f" · Recommended lineshape: {best['lineshape_hint']}",
                             f" · 권장 라인섀입: {best['lineshape_hint']}",
                             f" · 建议峰形：{best['lineshape_hint']}")
                out.append(Finding("ok", t("Reference", "레퍼런스", "参考数据库"), msg))
                hint = (best.get("lineshape_hint") or "").lower()
                if "asym" in hint and p.shape in ("GL_SUM", "GL_PRODUCT", "VOIGT") and p.asym.value == 0.0:
                    out.append(Finding("warn", t("Lineshape", "라인섀입", "峰形"), t(
                        f"{_label(p, i)}: '{best['state']}' is asymmetric. A symmetric GL shape can make the high-BE tail "
                        "look like another component (e.g. oxide) and overestimate it. Try GL_TAIL or DONIACH.",
                        f"{_label(p, i)}: '{best['state']}'는 비대칭 피크입니다 — 대칭 GL로 두면 "
                        f"고BE 꼬리가 다른 성분(산화물)으로 흡수돼 과대평가됩니다. GL_TAIL 또는 DONIACH로 바꾸세요.",
                        f"{_label(p, i)}：“{best['state']}”为非对称峰。使用对称 GL 峰形可能将高结合能侧的峰尾"
                        "误拟合为其他组分（如氧化物），导致含量高估。请尝试 GL_TAIL 或 DONIACH。")))
                if "satellite" in hint:
                    m = re.search(r"satellite\s*~?(\d+\.?\d*)", hint)
                    sat_be = float(m.group(1)) if m else c + 6.0
                    if wlo <= sat_be <= whi:
                        has_sat = any(_is_satellite_like(q) or abs(q.center.value - sat_be) < 1.5
                                      for q in peaks if q is not p)
                        if not has_sat:
                            out.append(Finding("warn", "Satellite", t(
                                f"'{best['state']}' is expected to have a satellite near {sat_be:.0f} eV — "
                                "without a satellite peak, its area may be absorbed into other components.",
                                f"'{best['state']}'는 ~{sat_be:.0f} eV에 satellite를 동반합니다 — "
                                f"satellite 피크 없이 fitting하면 그 면적이 다른 성분으로 샙니다.",
                                f"“{best['state']}”在约 {sat_be:.0f} eV 处应有卫星峰 — "
                                "若不拟合该峰，其面积可能被其他组分吸收。")))
            elif best_d <= DB_MATCH_TOL:
                out.append(Finding("ok", t("Reference", "레퍼런스", "参考数据库"), t(
                    f"{_label(p, i)} ({c:.2f} eV) ≈ {best['state']} ({best_d:.2f} eV from the literature range)",
                    f"{_label(p, i)} ({c:.2f} eV) ≈ {best['state']} (문헌 범위에서 {best_d:.2f} eV)",
                    f"{_label(p, i)} ({c:.2f} eV) ≈ {best['state']}（与文献范围相差 {best_d:.2f} eV）")))
            else:
                out.append(Finding("warn", t("Reference", "레퍼런스", "参考数据库"), t(
                    f"{_label(p, i)} ({c:.2f} eV): no known {el} {orb} state matches "
                    f"(nearest: {best['state']} at {best['be_eV']:.1f} eV, {best_d:.1f} eV away). "
                    "Check charge referencing, interference from other elements, and whether it is a satellite.",
                    f"{_label(p, i)} ({c:.2f} eV): {el} {orb}의 알려진 상태와 매칭되지 않습니다 "
                    f"(가장 가까운: {best['state']} {best['be_eV']:.1f} eV, {best_d:.1f} eV 차이). "
                    f"대전 보정, 다른 원소 간섭, satellite 여부를 확인하세요.",
                    f"{_label(p, i)} ({c:.2f} eV)：与已知 {el} {orb} 化学态均不匹配"
                    f"（最近的是 {best['state']}，{best['be_eV']:.1f} eV，相差 {best_d:.1f} eV）。"
                    "请检查电荷校正、其他元素干扰以及该峰是否为卫星峰。")))

        # ---------- doublet integrity ----------
        split = orb_info.get("spin_orbit_splitting_eV")
        ratio = orb_info.get("doublet_area_ratio")
        if split and split > 0.3:
            factor = refdb.ratio_factor(ratio)
            tied = sum(1 for p in peaks if p.center.expr and "center" in p.center.expr)
            if tied:
                out.append(Finding("ok", t("Doublet", "Doublet", "双峰"),
                    t(f"{tied} peaks are linked by constraints (splitting {split} eV · area ratio {ratio} held fixed).",
                      f"{tied}개 피크가 constraint로 짝지어져 있습니다 (간격 {split} eV · 면적비 {ratio} 고정 유지).",
                      f"{tied} 个峰已通过约束关联（分裂能 {split} eV · 面积比 {ratio} 保持固定）。")))
            for i, p in enumerate(peaks):
                if _is_satellite_like(p) or p.center.expr is not None:
                    continue
                if i < len(fractions) and fractions[i] < 10.0:
                    continue  # minor components: don't demand partners
                expected = p.center.value + split
                partner = None
                for j, q in enumerate(peaks):
                    if q is p:
                        continue
                    if abs(q.center.value - expected) < max(0.35, 0.15 * split):
                        partner = (j, q)
                        break
                if partner is None:
                    if expected <= whi:
                        out.append(Finding("bad", t("Doublet", "Doublet", "双峰"), t(
                            f"{_label(p, i)} ({p.center.value:.2f} eV): the {orb} doublet partner is missing — "
                            f"the {orb[-1]} partner ({ratio}) should be near {expected:.2f} eV. "
                            "Remove the free peak and add the pair again using '＋ Doublet' in the peak table.",
                            f"{_label(p, i)} ({p.center.value:.2f} eV): {orb} doublet 짝이 없습니다 — "
                            f"{expected:.2f} eV 부근에 {orb[-1]}짝({ratio})이 있어야 합니다. "
                            f"자유 피크를 지우고 피크 테이블의 '＋ Doublet'으로 다시 추가하세요.",
                            f"{_label(p, i)} ({p.center.value:.2f} eV)：缺少 {orb} 双峰的配对峰 — "
                            f"{orb[-1]} 组分（面积比 {ratio}）应位于约 {expected:.2f} eV。"
                            "请删除自由峰，并在峰表中使用“＋ 双峰”重新添加。")))
                    else:
                        out.append(Finding("info", t("Doublet", "Doublet", "双峰"), t(
                            f"{_label(p, i)}: doublet partner ({expected:.1f} eV) is outside the window — fitting only the main component is acceptable.",
                            f"{_label(p, i)}: doublet 짝({expected:.1f} eV)이 창 밖 — 주성분만 fitting하는 관례면 OK.",
                            f"{_label(p, i)}：双峰配对峰（{expected:.1f} eV）位于窗口之外 — 按惯例仅拟合主组分是可以的。")))
                elif partner[1].area.expr is None:
                    j, q = partner
                    r = q.area.value / max(p.area.value, 1e-9)
                    dev = abs(r - factor) / factor
                    dsplit = abs(q.center.value - p.center.value - split)
                    if dev > 0.25:
                        out.append(Finding("warn", t("Doublet", "Doublet", "双峰"), t(
                            f"{_label(p, i)}/{_label(q, j)}: area ratio {r:.2f} differs by {dev * 100:.0f}% "
                            f"from the theoretical {factor:.2f} ({ratio}). Fix the ratio unless there is a physical reason (e.g. Coster–Kronig).",
                            f"{_label(p, i)}/{_label(q, j)}: 면적비 {r:.2f} — 이론 {factor:.2f}({ratio})에서 "
                            f"{dev * 100:.0f}% 벗어났습니다. 물리적 근거(Coster-Kronig 등)가 없으면 비율을 고정하세요.",
                            f"{_label(p, i)}/{_label(q, j)}：面积比为 {r:.2f}，与理论值 {factor:.2f}（{ratio}）相差 "
                            f"{dev * 100:.0f}%。除非有物理依据（如 Coster–Kronig 效应），否则请固定面积比。")))
                    if dsplit > 0.2:
                        out.append(Finding("warn", t("Doublet", "Doublet", "双峰"), t(
                            f"{_label(p, i)}/{_label(q, j)}: splitting is {q.center.value - p.center.value:.2f} eV, "
                            f"{dsplit:.2f} eV from the theoretical {split} eV.",
                            f"{_label(p, i)}/{_label(q, j)}: 간격 {q.center.value - p.center.value:.2f} eV — "
                            f"이론 {split} eV에서 {dsplit:.2f} eV 벗어남.",
                            f"{_label(p, i)}/{_label(q, j)}：分裂能为 {q.center.value - p.center.value:.2f} eV，"
                            f"与理论值 {split} eV 相差 {dsplit:.2f} eV。")))

        # ---------- charge reference (C 1s region) ----------
        if el == "C" and orb == "1s":
            cands = [p for p in peaks if 283.8 <= p.center.value <= 286.2 and not _is_satellite_like(p)]
            if cands:
                main = max(cands, key=lambda p: p.area.value)
                dev = main.center.value - 284.8
                if abs(dev) > 0.25:
                    out.append(Finding("warn", t("Charge reference", "대전 보정", "电荷校正"), t(
                        f"C-C peak is at {main.center.value:.2f} eV, {dev:+.2f} eV from the 284.8 reference. "
                        "Apply a global correction with BE Shift in the Regions panel (C-C→284.8 button).",
                        f"C-C 피크가 {main.center.value:.2f} eV — 기준 284.8에서 {dev:+.2f} eV. "
                        f"Regions 패널의 BE Shift로 전체 보정을 하세요 (C-C→284.8 버튼).",
                        f"C-C 峰位于 {main.center.value:.2f} eV，与 284.8 eV 参考值相差 {dev:+.2f} eV。"
                        "请使用区域面板中的 BE Shift 进行整体校正（C-C→284.8 按钮）。")))
                else:
                    out.append(Finding("ok", t("Charge reference", "대전 보정", "电荷校正"), t(
                        f"C-C is at {main.center.value:.2f} eV — consistent with the 284.8 reference.",
                        f"C-C {main.center.value:.2f} eV — 284.8 기준 OK.",
                        f"C-C 位于 {main.center.value:.2f} eV — 符合 284.8 eV 参考值。")))

    # ---------- per-peak necessity: would the fit survive without it? ----------
    out.extend(_necessity_findings(region))

    # ---------- residual statistics (one item) ----------
    d = diagnose.diagnose(region)
    if d.delta_bic is not None and d.delta_bic < -10.0 and not d.negative_structure:
        sev = "bad"
    elif d.z_score < 3.0 or (d.negative_structure and d.z_score < 5.0):
        sev = "ok"
    else:
        sev = "warn"
    out.append(Finding(sev, t("Residual statistics", "잔차 통계", "残差统计"),
                       f"{d.verdict} — {d.detail.splitlines()[0]}"))

    return AuditReport(out, d)


def _necessity_findings(region: Region) -> list[Finding]:
    """Leave-one-out model comparison: refit WITHOUT each peak (doublet pairs
    removed as a unit) and compare BIC. If the model is just as good without a
    peak — the 'adding it changed nothing' case — the data does not demand it.
    dBIC > +10 without it = strongly required (standard nested-model criterion).
    """
    import copy

    from .. import refdb as _refdb

    peaks = region.peaks
    testable = [i for i, p in enumerate(peaks) if p.kind != "doublet_partner"]
    if len(peaks) < 2 or len(testable) < 2:
        return []  # removing the only component isn't a meaningful comparison
    if len(peaks) > 12:
        return [Finding("info", t("Necessity", "필요성", "必要性"), t(
            "Per-peak necessity testing (leave-one-out) was skipped because the model has more than 12 peaks.",
            "피크가 12개를 넘어 피크별 필요성 검정(leave-one-out)을 건너뜁니다.",
            "模型峰数超过 12 个，已跳过逐峰必要性检验（留一法）。"))]

    base = copy.deepcopy(region)
    res0 = fitting.fit_region(base)
    i1, i2 = base.crop_indices()
    r0 = res0.residual[i1: i2 + 1]
    n = r0.size
    bic0 = diagnose._bic(float(np.sum(r0 * r0)), n, diagnose._nvarys(base.peaks))

    def partner_of(pks: list[Peak], idx: int) -> int | None:
        pat = f"p{idx}_center"
        for j, q in enumerate(pks):
            if j != idx and q.kind == "doublet_partner" and pat in (q.center.expr or ""):
                return j
        return None

    out: list[Finding] = []
    for i in testable:
        p = base.peaks[i]
        name = p.label or f"Peak {i + 1}"
        trial = copy.deepcopy(base)
        drop = [i]
        j = partner_of(trial.peaks, i)
        if j is not None:
            drop.append(j)
        for k in sorted(drop, reverse=True):
            del trial.peaks[k]
            _refdb.reindex_exprs_after_delete(trial.peaks, k)
        if not trial.peaks:
            continue
        res1 = fitting.fit_region(trial)
        r1 = res1.residual[i1: i2 + 1]
        bic1 = diagnose._bic(float(np.sum(r1 * r1)), n, diagnose._nvarys(trial.peaks))
        dbic = bic1 - bic0  # positive = worse without this peak = it is needed
        unit = t("doublet pair", "doublet 쌍", "双峰对") if j is not None else t("peak", "피크", "峰")
        if dbic > 10.0:
            out.append(Finding("ok", t("Necessity", "필요성", "必要性"), t(
                f"{name}: necessary component — removing this {unit} clearly worsens the fit (ΔBIC +{dbic:.0f}).",
                f"{name}: 필수 성분 — 이 {unit}을 빼면 fitting이 명확히 나빠집니다 (ΔBIC +{dbic:.0f}).",
                f"{name}：必要组分 — 移除此{unit}会明显降低拟合质量（ΔBIC +{dbic:.0f}）。")))
        elif dbic > 0.0:
            out.append(Finding("warn", t("Necessity", "필요성", "必要性"), t(
                f"{name}: weak contribution (ΔBIC +{dbic:.0f} if removed — below +10 is weak evidence). "
                "Check for chemical justification.",
                f"{name}: 기여가 약합니다 (빼면 ΔBIC +{dbic:.0f} — +10 미만은 약한 근거). "
                f"화학적 근거를 확인하세요.",
                f"{name}：贡献较弱（移除后 ΔBIC +{dbic:.0f} — 小于 +10 属于较弱证据）。"
                "请确认是否有化学依据。")))
        else:
            out.append(Finding("bad", t("Necessity", "필요성", "必要性"), t(
                f"{name}: removing it leaves the fit unchanged or improves it (ΔBIC {dbic:+.0f}) — "
                f"the data do not require this {unit}. If adding it made no visible difference, this is why; "
                "remove it unless a known reference state provides chemical justification.",
                f"{name}: 빼도 fitting이 같거나 더 좋습니다 (ΔBIC {dbic:+.0f}) — "
                f"데이터가 이 {unit}을 요구하지 않습니다. '추가 전후가 똑같다'면 바로 이 경우 — "
                f"화학적 근거(레퍼런스의 알려진 상태)가 없으면 제거하세요.",
                f"{name}：移除后拟合不变或更好（ΔBIC {dbic:+.0f}）— 数据并不需要此{unit}。"
                "若添加前后看不出差别，原因就在这里；除非参考数据库中的已知化学态可提供依据，否则请移除。")))
    return out
