"""Editor for user reference-DB entries (saved to ~/.xpsfit/user_refdb.json)."""
from __future__ import annotations

from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QGroupBox,
    QLabel, QLineEdit, QVBoxLayout,
)

from .. import refdb
from .i18n import current_language, t


class StateEditorDialog(QDialog):
    """Add or edit one chemical state with the user's own citation.
    Same state name as a built-in entry -> your value overrides it (★)."""

    def __init__(self, element: str = "", orbital: str = "",
                 state: dict | None = None, parent=None):
        super().__init__(parent)
        self.setWindowTitle(t("Add / edit my reference", "내 레퍼런스 추가/수정", "添加 / 编辑我的参考值"))
        self.resize(520, 0)
        lay = QVBoxLayout(self)
        info = QLabel(t(
            "Saved to <code>~/.xpsfit/user_refdb.json</code>; it is kept across updates and can be copied to another computer.<br>"
            "Saving with the <b>same state name</b> as a built-in entry overrides it (★).",
            "저장 위치: <code>~/.xpsfit/user_refdb.json</code> — 앱을 업데이트해도 유지되고, "
            "이 파일을 복사하면 다른 컴퓨터로 옮길 수 있습니다.<br>"
            "내장 항목과 <b>같은 상태 이름</b>으로 저장하면 그 값을 덮어씁니다 (★ 표시).",
            "保存位置：<code>~/.xpsfit/user_refdb.json</code>；更新后仍会保留，也可复制到其他电脑。<br>"
            "若与内置条目使用<b>相同的化学态名称</b>，将覆盖该条目（★）。"))
        info.setWordWrap(True)
        info.setProperty("class", "subtle")
        lay.addWidget(info)

        form = QFormLayout()
        self.el_edit = QLineEdit(element)
        self.el_edit.setPlaceholderText(t("e.g. Ni", "예: Ni", "例如：Ni"))
        self.orb_edit = QLineEdit(orbital)
        self.orb_edit.setPlaceholderText(t("e.g. 2p", "예: 2p", "例如：2p"))
        form.addRow(t("Element:", "원소:", "元素："), self.el_edit)
        form.addRow(t("Orbital:", "오비탈:", "轨道："), self.orb_edit)
        self.name_edit = QLineEdit(state.get("state", "") if state else "")
        self.name_edit.setPlaceholderText(t("e.g. Ni-Fe LDH (our lab)", "예: Ni-Fe LDH (우리 랩)", "例如：Ni-Fe LDH（本实验室）"))
        form.addRow(t("State name*:", "상태 이름*:", "化学态名称*："), self.name_edit)
        self.be_spin = QDoubleSpinBox()
        self.be_spin.setRange(0.0, 1500.0)
        self.be_spin.setDecimals(2)
        self.be_spin.setSuffix(" eV")
        self.be_spin.setValue(state.get("be_eV", 285.0) if state else 285.0)
        form.addRow(t("BE (principal component)*:", "BE (주성분)*:", "结合能（主组分）*："), self.be_spin)
        self.lo_spin = QDoubleSpinBox()
        self.hi_spin = QDoubleSpinBox()
        for s in (self.lo_spin, self.hi_spin):
            s.setRange(0.0, 1500.0)
            s.setDecimals(2)
            s.setSuffix(" eV")
        rng = (state or {}).get("range")
        self.lo_spin.setValue(rng[0] if rng else self.be_spin.value() - 0.3)
        self.hi_spin.setValue(rng[1] if rng else self.be_spin.value() + 0.3)
        self.be_spin.valueChanged.connect(self._sync_range_defaults)
        form.addRow(t("Literature range (low):", "문헌 범위 (하한):", "文献范围（下限）："), self.lo_spin)
        form.addRow(t("Literature range (high):", "문헌 범위 (상한):", "文献范围（上限）："), self.hi_spin)
        self.hint_edit = QLineEdit((state or {}).get("lineshape_hint", ""))
        self.hint_edit.setPlaceholderText(t("e.g. asymmetric (DS), strong satellite ~786",
                                            "예: asymmetric (DS), strong satellite ~786",
                                            "例如：非对称（DS）、强卫星峰约 786 eV"))
        form.addRow(t("Lineshape hint:", "라인섀입 힌트:", "峰形提示："), self.hint_edit)
        self._note_key = f"notes_{current_language()}"
        self.note_edit = QLineEdit((state or {}).get(self._note_key, ""))
        self.note_edit.setPlaceholderText(t("Notes (optional)", "메모 (선택)", "备注（可选）"))
        form.addRow(t("Notes:", "메모:", "备注："), self.note_edit)
        self.ref_edit = QLineEdit((state or {}).get("ref", ""))
        self.ref_edit.setPlaceholderText(t("e.g. Kim et al., J. Mater. Chem. A 13 (2025) 1234",
                                           "예: Kim et al., J. Mater. Chem. A 13 (2025) 1234",
                                           "例如：Kim 等，J. Mater. Chem. A 13 (2025) 1234"))
        form.addRow(t("Source*:", "출처*:", "文献来源*："), self.ref_edit)
        lay.addLayout(form)

        # extra metadata, needed only when this element/orbital is new
        self.meta_box = QGroupBox(t("New element/orbital details (only for combinations not in the database)",
                                    "새 원소/오비탈 정보 (DB에 없는 조합일 때만)",
                                    "新元素/轨道信息（仅用于数据库中不存在的组合）"))
        mf = QFormLayout(self.meta_box)
        self.split_spin = QDoubleSpinBox()
        self.split_spin.setRange(0.0, 60.0)
        self.split_spin.setDecimals(2)
        self.split_spin.setSuffix(" eV")
        self.split_spin.setSpecialValueText(t("None (s orbital)", "없음 (s 오비탈)", "无（s 轨道）"))
        mf.addRow(t("Spin-orbit splitting:", "Spin-orbit splitting:", "自旋轨道分裂能："), self.split_spin)
        self.ratio_edit = QLineEdit()
        self.ratio_edit.setPlaceholderText("p: 2:1 · d: 3:2 · f: 4:3")
        mf.addRow(t("Doublet area ratio:", "Doublet 면적비:", "双峰面积比："), self.ratio_edit)
        self.rsf_spin = QDoubleSpinBox()
        self.rsf_spin.setRange(0.01, 100.0)
        self.rsf_spin.setDecimals(2)
        self.rsf_spin.setValue(1.0)
        mf.addRow(t("RSF (C 1s=1):", "RSF (C 1s=1):", "相对灵敏度因子（C 1s=1）："), self.rsf_spin)
        lay.addWidget(self.meta_box)
        self.el_edit.textChanged.connect(self._update_meta_visibility)
        self.orb_edit.textChanged.connect(self._update_meta_visibility)
        self._update_meta_visibility()

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save
                                   | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        lay.addWidget(buttons)
        self.saved_key: tuple[str, str] | None = None

    def _sync_range_defaults(self) -> None:
        self.lo_spin.setValue(self.be_spin.value() - 0.3)
        self.hi_spin.setValue(self.be_spin.value() + 0.3)

    def _combo_exists(self) -> bool:
        el = self.el_edit.text().strip().capitalize()
        orb = self.orb_edit.text().strip().lower()
        db = refdb.elements()
        return el in db and orb in db[el]

    def _update_meta_visibility(self) -> None:
        self.meta_box.setVisible(not self._combo_exists())
        self.adjustSize()

    def _save(self) -> None:
        el = self.el_edit.text().strip().capitalize()
        orb = self.orb_edit.text().strip().lower()
        name = self.name_edit.text().strip()
        ref = self.ref_edit.text().strip()
        if not el or not orb or not name or not ref:
            self.ref_edit.setPlaceholderText(t(
                "Element, orbital, state name, and source are required.",
                "원소/오비탈/상태 이름/출처는 필수입니다",
                "元素、轨道、化学态名称和文献来源均为必填项。"))
            return
        state = {
            "state": name,
            "be_eV": self.be_spin.value(),
            "range": [self.lo_spin.value(), self.hi_spin.value()],
            "lineshape_hint": self.hint_edit.text().strip() or None,
            self._note_key: self.note_edit.text().strip() or None,
            "ref": ref,
        }
        meta = None
        if not self._combo_exists():
            meta = {
                "spin_orbit_splitting_eV": self.split_spin.value() or None,
                "doublet_area_ratio": self.ratio_edit.text().strip() or None,
                "rsf": self.rsf_spin.value(),
            }
        refdb.save_user_state(el, orb, state, orbital_meta=meta)
        self.saved_key = (el, orb)
        self.accept()
