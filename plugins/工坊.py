# -*- coding: utf-8 -*-
import os, re, json, copy, shutil, tempfile, time, math, threading, traceback
from PySide6.QtCore import Qt, Signal, QTimer, QPoint, QRect, QRectF
from PySide6.QtGui import QPainter, QTransform
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit,
    QTableWidgetItem, QAbstractItemView, QProgressBar, QFrame,
    QApplication, QStackedWidget, QDoubleSpinBox, QGridLayout, QComboBox, QScrollArea, QDialog, QTextBrowser
)
from _公共库 import (
    json_to_uasset, WORKSPACE_DIR, clean_path, to_win_long_path, to_cli_ue,
    resolve_home_param, build_or_load_src_index, find_tool_exe, resolve_tool_with_cfg
)
from _自动写入引擎 import UAssetPatchEngine, process_file_group, copy_asset_bundle, backup_asset_bundle
from _资产查看器 import _UASSET_VAL_CACHE, _load_uasset_json
from _界面库 import (
    extract_mime_paths, enable_smooth_scroll, enable_rubber_band_select,
    ThemedCheckBox, StyledActionBtn, ThemedTableWidget, ThemedMenu, ask_yes_no_sync,
    _get_host_palette, apply_pb_theme, _ui_ratio, lock_no_squeeze
)

META = {"名称": "工坊", "版本": "0.6.12.12", "尺寸": (940, 640), "顺序": 45}
RECIPE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "工坊")

def parse_recipe_txt(fp: str) -> dict:
    rec, sec, code_lns = {"file": fp, "信息": {}, "页面": {}, "扫描": {}, "名称映射": {}, "参数": [], "规则": [], "脚本": ""}, "", []
    with open(to_win_long_path(fp), "r", encoding="utf-8-sig") as f:
        for raw in f:
            s_ln = raw.strip()
            if s_ln.startswith("[") and s_ln.endswith("]"): sec = s_ln[1:-1].strip(); continue
            if sec == "脚本": code_lns.append(raw.rstrip("\r\n")); continue
            if not s_ln or s_ln.startswith(("#", ";")): continue
            if sec == "规则":
                if len(pts := [x.strip() for x in s_ln.split("|")]) >= 3:
                    rec["规则"].append((pts[0], pts[1], pts[2], pts[3] if len(pts) > 3 else ""))
            elif "=" in s_ln:
                k, v = [x.strip() for x in s_ln.split("=", 1)]
                if sec in ("信息", "页面", "扫描"): rec[sec][k] = v
                elif sec == "名称映射": rec["名称映射"][k.lower()] = v
                elif sec == "参数":
                    pts = [x.strip() for x in v.split("|")]
                    rec["参数"].append((k, pts[0] if pts else "text", pts[1] if len(pts) > 1 else k, pts[2] if len(pts) > 2 else ""))
    rec["脚本"] = "\n".join(code_lns).strip()
    if rec["脚本"]:
        ns = {"os": os, "re": re, "json": json, "copy": copy, "shutil": shutil, "to_win_long_path": to_win_long_path, "clean_path": clean_path, "__builtins__": __builtins__}
        exec(compile(rec["脚本"], fp, "exec"), ns); rec["_ns"] = ns
    return rec

class RecipeScriptAPI:
    def __init__(self, page, ue_cli: str, usm: str, dst_ws: str = "", make_bak: bool = True, targets=None, jdata=None, rel_p: str = "", src_fp: str = ""):
        self.page, self.ue_cli, self.usm, self.dst_ws, self.make_bak = page, ue_cli, usm, dst_ws, make_bak
        self.targets, self.json, self.params = targets or [], jdata, dict(page.param_values)
        self.rel_path, self.src_path, self.filename = rel_p, src_fp, os.path.basename(src_fp) if src_fp else ""
        self._placeholders, self._labels, self._title, self._eng, self._ctx = {}, {}, None, None, None
    def log(self, msg: str): self.page.log(msg)
    def progress(self, pct: int): self.page.app.ui_call(lambda: self.page._alive and self.page.pb.setValue(max(0, min(100, int(pct)))))
    def set_placeholder(self, pk: str, txt: str): self._placeholders[pk] = str(txt)
    def set_label(self, pk: str, txt: str): self._labels[pk] = str(txt)
    def set_title(self, txt: str): self._title = str(txt)
    def load_json(self, src_fp: str):
        src_d, dst = self.page._get_dirs()
        rel = os.path.relpath(src_fp, src_d) if src_fp else ""
        out_u = os.path.join(dst, rel) if rel and not rel.startswith("..") else ""
        base_u = out_u if (out_u and os.path.isfile(to_win_long_path(out_u))) else src_fp
        return _load_uasset_json(base_u, self.ue_cli, self.usm, find_tool_exe("AssetDiff") or resolve_tool_with_cfg(self.page.app, "UAssetGUI"), True, pooled=True)
    def save_json_to_ws(self, jdata: dict, rel_p: str) -> bool:
        out_u = os.path.join(self.dst_ws, rel_p); os.makedirs(to_win_long_path(os.path.dirname(out_u)), exist_ok=True)
        if self.make_bak and os.path.isfile(to_win_long_path(out_u)): backup_asset_bundle(out_u)
        fd, tf = tempfile.mkstemp(suffix=".json"); os.close(fd)
        try:
            with open(tf, "w", encoding="utf-8") as f: json.dump(jdata, f, ensure_ascii=False)
            ok, _ = json_to_uasset(tf, out_u, self.ue_cli, self.usm)
            if ok: _UASSET_VAL_CACHE.pop(out_u, None)
            return bool(ok)
        finally:
            if os.path.exists(tf): os.remove(tf)
    def patch_file(self, rel_p: str, src_fp: str, ops: list, tier: int = 1, exp_idx: int = 1, obj_name: str = "") -> bool:
        if not ops: return False
        if self._eng is None:
            hp = self.page.app.shared.get("home_page"); self._eng = UAssetPatchEngine(self.page)
            def _res(dk, aq): hd = hp.dirs.get(dk, "") if (dk != "02_MOD解包" and hp and hasattr(hp, "dirs")) else ""; return next((c for c in (os.path.join(hd, aq), os.path.join(hd, os.path.basename(aq))) if hd and aq and os.path.isfile(to_win_long_path(c))), "")
            self._ctx = {"ue_cli": self.ue_cli, "usm_p": self.usm, "gui_exe": "", "make_bak": self.make_bak, "allow_whole": True, "dual_json": True, "lcs_align": True, "schema_merge": True, "entropy_guard": True, "cross_remap": True, "resolve_asset_fn": _res}
        out_u = os.path.join(self.dst_ws, rel_p)
        if not os.path.isfile(to_win_long_path(out_u)): copy_asset_bundle(os.path.splitext(src_fp)[0], os.path.splitext(out_u)[0], overwrite=False)
        rec_w = [{"ap": rel_p, "ua_fp": out_u, "exp_idx": exp_idx, "obj_name": obj_name, "ops": ops}]
        st, _, _, _, lg = process_file_group(self._eng, out_u, rec_w, tier, self._ctx)
        if st == "hard": st, _, _, _, lg = process_file_group(self._eng, out_u, rec_w, 2, self._ctx)
        if lg: self.log(lg)
        if st == "ok": _UASSET_VAL_CACHE.pop(out_u, None)
        return st == "ok"
class RecipeWorkPage(QWidget):
    def __init__(self, app, on_back):
        super().__init__()
        self.app, self.on_back, self.recipe, self.busy, self._alive, self._recipe_cache = app, on_back, None, False, True, {}
        self._build_ui()

    def _get_dirs(self):
        hp = self.app.shared.get("home_page")
        if hp and hasattr(hp, "dirs"): return hp.dirs.get("01_游戏原文件", ""), hp.dirs.get("03_打包工作区", "")
        ws = clean_path(WORKSPACE_DIR); return os.path.join(ws, "01_游戏原文件"), os.path.join(ws, "03_打包工作区")

    def _get_pal(self):
        tp = _get_host_palette(self)
        fb = {"bg": tp["btn_bg"], "hover": tp.get("btn_hover") or tp["bg"], "fg": tp["fg"], "sub": tp["sub"], "bd": tp["border"], "border_width": tp.get("border_width", 1.2)}
        s4 = {"bg": tp["accent"], "hover": fb["hover"], "fg": tp["hi_fg"], "sub": tp["hi_fg"], "bd": tp["accent"], "border_width": tp.get("border_width", 1.2)}
        mk = lambda k, dfb=fb: {**dfb, **(tp.get(k) if isinstance(tp.get(k), dict) else {}), **({"btn_grad": tp["btn_grad"]} if (k == "step4" and tp.get("btn_grad")) else {})}
        return {"tp": tp, "step1": mk("step1"), "step2": mk("step2"), "step4": mk("step4", s4)}

    def apply_theme(self):
        p, r = self._get_pal(), _ui_ratio(); tp = p["tp"]; fg_c, sub_c = tp["fg"], tp["sub"]
        for i, (btn, sk) in enumerate(((self.btn_back, "step2"), (self.btn_scan, "step1"), (self.btn_all, "step2"), (self.btn_run, "step4"))):
            btn._scale = r; btn._rgb_off = i * 0.16; btn._bg_cache_key = None; btn.set_theme(p[sk]); btn._sync_fx_timer(); btn.update()
        self.btn_back.setFixedWidth(round(135 * r))
        rw = int(re.sub(r"[^0-9]", "", str((self.recipe or {}).get("页面", {}).get("右侧宽度", 360))) or 360)
        self.r_wrap.setFixedWidth(round(rw * r)); lock_no_squeeze(self.btn_back, self.btn_scan, self.btn_all, self.btn_run)
        self.lbl_s.setStyleSheet(f"color: {sub_c}; background: transparent;")
        if getattr(self, "lbl_param_hint", None) is not None: self.lbl_param_hint.setStyleSheet(f"color: {sub_c}; background: transparent;")
        for lb in self.findChildren(QLabel):
            if lb not in (self.lbl_s, getattr(self, "lbl_param_hint", None)):
                lb.setStyleSheet(f"color: {fg_c}; background: transparent;" + (" font-weight: bold;" if lb.font().bold() or lb is getattr(self, "lbl_param_hdr", None) else ""))
        apply_pb_theme(self.pb, self.app, self.pb.value() >= 100)
        th_sig = (tp.get("bg"), tp.get("card"), tp.get("accent"), tp.get("fg"), round(r, 2))
        if getattr(self, "_last_th_sig", None) != th_sig:
            self._last_th_sig = th_sig
            for w in [self, *self.findChildren(QWidget)]: w.style().unpolish(w); w.style().polish(w); w.update()
        self.tbl.viewport().update()

    def _build_ui(self):
        r, pal = _ui_ratio(), self._get_pal()
        root = QVBoxLayout(self); root.setContentsMargins(round(10*r), round(10*r), round(10*r), round(10*r)); root.setSpacing(round(8*r))
        def _card(m=(10, 8, 10, 8), sp=6):
            f = QFrame(); f.setObjectName("Card"); l = QVBoxLayout(f); l.setContentsMargins(*m); l.setSpacing(sp); return f, l
        top_c = QFrame(); top_c.setObjectName("Card"); top = QHBoxLayout(top_c); top.setContentsMargins(round(12*r), round(8*r), round(12*r), round(8*r))
        self.btn_back = StyledActionBtn("← 返回工坊目录", pal["step2"], height=round(30*r)); self.btn_back.clicked.connect(self.on_back)
        self.lbl_title = QLabel(""); self.lbl_title.setStyleSheet(f"font-weight: bold; font-size: {round(15*r)}px;"); self.lbl_s = QLabel("")
        for w in (self.btn_back, self.lbl_title, self.lbl_s): top.addWidget(w); top.addSpacing(10)
        top.addStretch(1); root.addWidget(top_c)
        r1 = QHBoxLayout()
        self.btn_scan = StyledActionBtn("🔍 1. 扫描 01_游戏原文件 匹配目标", pal["step1"], height=round(34*r)); self.btn_scan.clicked.connect(self.on_scan)
        self.ent_filter = QLineEdit(self); self.ent_filter.textChanged.connect(self._filter_table)
        r1.addWidget(self.btn_scan, 2); r1.addWidget(self.ent_filter, 3); root.addLayout(r1)
        mid = QHBoxLayout(); mid.setSpacing(round(10*r)); root.addLayout(mid, 1)
        self.tbl = ThemedTableWidget(["资产名称", "相对路径"], app=self.app, row_height=round(30*r))
        self.tbl.set_col_texts_provider(lambda c: [self.tbl.item(i, c).text() for i in range(self.tbl.rowCount()) if self.tbl.item(i, c)] if c == 0 else [])
        self.tbl.set_col_schema(["fit_once", "stretch"]); self.tbl.horizontalHeader().setStretchLastSection(True); self.tbl.setWordWrap(False)
        self.tbl.setSelectionBehavior(QAbstractItemView.SelectRows); self.tbl.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tbl.itemSelectionChanged.connect(self._on_sel_preview); enable_rubber_band_select(self.tbl)
        self.tbl.setMouseTracking(True); self._hover_tm = QTimer(self); self._hover_tm.setSingleShot(True); self._hover_fp = ""
        self._hover_tm.timeout.connect(lambda: self._hover_fp and self._hover_fp not in _UASSET_VAL_CACHE and threading.Thread(target=lambda fp=self._hover_fp: _load_uasset_json(fp, to_cli_ue(resolve_home_param(self.app, META["名称"], "目标UE版本", "打包引擎")), resolve_home_param(self.app, META["名称"], "全局符号字典", "全局符号字典"), find_tool_exe("AssetDiff") or resolve_tool_with_cfg(self.app, "UAssetGUI"), True, pooled=True), daemon=True).start())
        self.tbl.cellEntered.connect(lambda rh, _: (0 <= rh < self.tbl.rowCount()) and (d := self.tbl.item(rh, 0).data(Qt.UserRole)) and d[1] not in _UASSET_VAL_CACHE and (setattr(self, "_hover_fp", d[1]), self._hover_tm.start(60)))
        tc, tl = _card((8, 8, 8, 8)); tl.addWidget(self.tbl); mid.addWidget(tc, 3)
        self.r_wrap = QWidget(); rs = QVBoxLayout(self.r_wrap); rs.setContentsMargins(0, 0, 0, 0); rs.setSpacing(8); mid.addWidget(self.r_wrap, 0)
        pc, p_outer = _card(); self.lbl_param_hdr = QLabel(""); self.lbl_param_hdr.setStyleSheet("font-weight: bold;"); self.lbl_param_hdr.hide(); p_outer.addWidget(self.lbl_param_hdr)
        p_sc = QScrollArea(); p_sc.setFrameShape(QFrame.NoFrame); p_sc.setWidgetResizable(True); enable_smooth_scroll(p_sc)
        p_sc.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; border: none; }")
        p_inner = QWidget(); self.param_lay = QVBoxLayout(p_inner); self.param_lay.setContentsMargins(0, 0, 4, 0); self.param_lay.setSpacing(6); self.param_lay.setAlignment(Qt.AlignTop)
        self.lbl_param_hint = QLabel(""); self.lbl_param_hint.setWordWrap(True); self.param_lay.addWidget(self.lbl_param_hint)
        p_sc.setWidget(p_inner); p_outer.addWidget(p_sc, 1)
        self.lbl_param_box_t = QLabel("⚙️ 当前选中资产 · 专属调节项:"); rs.addWidget(self.lbl_param_box_t); rs.addWidget(pc, 3); rs.addSpacing(4)
        self.pb = QProgressBar(); self.pb.setRange(0, 100); self.txt_log = QPlainTextEdit(); self.txt_log.setReadOnly(True); enable_smooth_scroll(self.txt_log)
        lc, ll = _card(); self.lbl_log_box_t = QLabel("📋 预览与执行日志:"); ll.addWidget(self.lbl_log_box_t); ll.addWidget(self.pb); ll.addWidget(self.txt_log, 1); rs.addWidget(lc, 2)
        bot = QHBoxLayout()
        self.btn_all = StyledActionBtn("全选可见项", pal["step2"], height=round(38*r)); self.btn_all.clicked.connect(self.tbl.selectAll)
        self.btn_run = StyledActionBtn("🚀 2. 执行配方并写入 03_打包工作区", pal["step4"], height=round(38*r)); self.btn_run.clicked.connect(self.on_run)
        bot.addWidget(self.btn_all, 1); bot.addWidget(self.btn_run, 3); root.addLayout(bot)

    def load_recipe(self, recipe: dict, pre_scanned=None):
        if self.recipe and self.recipe.get("file"): self._recipe_cache[self.recipe["file"]] = (dict(self.param_values), getattr(self, "_pre_scanned", None))
        self.recipe = recipe; fp_k = recipe.get("file", ""); cached_pv, cached_sc = self._recipe_cache.get(fp_k, (None, None))
        info, pg, sc = recipe["信息"], recipe.get("页面", {}), recipe["扫描"]
        self.btn_back._title = self.btn_back._orig_title = pg.get("返回按钮", "← 返回工坊目录")
        self.lbl_title.setText(info.get("名称", os.path.basename(fp_k))); self.lbl_s.setText(info.get("说明", ""))
        self.btn_scan._title = self.btn_scan._orig_title = pg.get("扫描按钮", "🔍 1. 扫描 01_游戏原文件 匹配目标")
        self.ent_filter.setPlaceholderText(pg.get("筛选提示", "输入关键词筛选资产..."))
        self.ent_filter.blockSignals(True); self.ent_filter.setText(sc.get("默认筛选", "")); self.ent_filter.blockSignals(False)
        self.tbl.setHorizontalHeaderLabels(([x.strip() for x in pg.get("表格列头", "资产名称, 相对路径").split(",") if x.strip()] + ["资产名称", "相对路径"])[:2])
        self.lbl_param_box_t.setText(pg.get("参数标题", "⚙️ 当前选中资产 · 专属调节项:")); self.lbl_log_box_t.setText(pg.get("日志标题", "📋 预览与执行日志:"))
        self.btn_all._title = self.btn_all._orig_title = pg.get("全选按钮", "全选可见项")
        self.btn_run._title = self.btn_run._orig_title = pg.get("执行按钮", "🚀 2. 执行配方并写入 03_打包工作区")
        self.param_values = dict(cached_pv) if cached_pv is not None else {k: (d.lower() in ("true", "1", "yes", "是") if t == "bool" else (float(d) if t in ("float", "int") and d.replace(".", "", 1).lstrip("-").isdigit() else (1.0 if t in ("float", "int") else d))) for k, t, _, d in recipe["参数"]}
        self._hover_fp = ""; self._hover_tm.stop(); self.tbl.clearContents(); self.tbl.setRowCount(0); self.txt_log.clear(); self.pb.setValue(0)
        self._pre_scanned = pre_scanned if pre_scanned is not None else cached_sc
        has_auto = bool(self._pre_scanned) or (sc.get("自动扫描", "").lower() in ("true", "1", "yes", "是"))
        self._rebuild_right_params(set() if has_auto else (None if recipe["参数"] else set()), "⏳ 正在预读取首项资产参数..." if has_auto else pg.get("参数空提示", "👈 请在左侧点击选择资产，自动加载专属可调参数"))
        self.apply_theme()
        if self._pre_scanned is not None: self._apply_scan_results(self._pre_scanned, silent=True)
        elif has_auto: self.on_scan()
    def log(self, msg: str, clear: bool = False):
        def _do():
            if not getattr(self, "_alive", True) or not hasattr(self, "txt_log"): return
            if clear: self.txt_log.clear()
            self.txt_log.appendPlainText(msg); self.txt_log.verticalScrollBar().setValue(self.txt_log.verticalScrollBar().maximum())
        self.app.ui_call(_do)

    def _rebuild_right_params(self, active_keys, title_txt: str):
        while self.param_lay.count():
            it = self.param_lay.takeAt(0)
            if w := it.widget(): w.hide(); w.setParent(None); w.deleteLater()
            elif it.layout():
                while it.layout().count():
                    if sw := it.layout().takeAt(0).widget(): sw.hide(); sw.setParent(None); sw.deleteLater()
        self.lbl_param_hint = None; self.param_widgets, self.param_labels = {}, {}; self.lbl_param_hdr.setText(title_txt); self.lbl_param_hdr.setVisible(bool(title_txt)); shown = 0
        for pk, pt, pl, pd in self.recipe["参数"]:
            if active_keys is not None and pk not in active_keys: continue
            rl, cv = QVBoxLayout(), self.param_values.get(pk, pd); rl.setSpacing(round(3 * _ui_ratio()))
            if pt == "bool":
                w = ThemedCheckBox(pl, self.app); w.setChecked(bool(cv)); w.stateChanged.connect(lambda st, k=pk: self.param_values.__setitem__(k, bool(st))); rl.addWidget(w)
            else:
                lb = QLabel(f"{pl}:"); lb.setWordWrap(True); self.param_labels[pk] = lb; rl.addWidget(lb)
                if pt in ("float", "int"):
                    w = QDoubleSpinBox(); w.setRange(-99999.0, 99999.0); w.setDecimals(2 if pt == "float" else 0); w.setValue(float(cv)); w.valueChanged.connect(lambda val, k=pk: self.param_values.__setitem__(k, val))
                elif pt.startswith("select:"):
                    opts = [x.strip() for x in pt.split(":", 1)[1].split(",") if x.strip()]; w = QComboBox(); w.addItems(opts)
                    if str(cv) in opts: w.setCurrentText(str(cv))
                    w.currentTextChanged.connect(lambda txt, k=pk: self.param_values.__setitem__(k, txt.strip()))
                else:
                    w = QLineEdit(str(cv), self); w.setPlaceholderText(pl); w.textChanged.connect(lambda txt, k=pk: self.param_values.__setitem__(k, txt.strip()))
                rl.addWidget(w)
            if isinstance(w, (QComboBox, QDoubleSpinBox)):
                w.setFocusPolicy(Qt.StrongFocus)
                w.wheelEvent = lambda ev, _w=w: (ev.ignore() if not _w.hasFocus() else type(_w).wheelEvent(_w, ev))
            self.param_lay.addLayout(rl); self.param_widgets[pk] = w; shown += 1
        if shown == 0: self.param_lay.addWidget(QLabel("⚠ 当前选中资产没有匹配本配方的可调参数"))

    def on_scan(self):
        if self.busy or not self.recipe: return
        src_dir, _ = self._get_dirs()
        if not os.path.isdir(to_win_long_path(src_dir)):
            self.log("⚠ 01_游戏原文件 目录为空！请先在首页解包游戏原文件。", True); self.app.beep("warn"); self.app.toast("⚠ 01_游戏原文件 目录为空", "warn", 2400); return
        sc = self.recipe["扫描"]; cands = [os.path.join(src_dir, d) for d in (x.strip() for x in sc.get("目录", "").split(",") if x.strip()) if os.path.isdir(to_win_long_path(os.path.join(src_dir, d)))]
        roots = cands or [src_dir]; self.busy = True; self.btn_scan.setEnabled(False); self.btn_run.setEnabled(False)
        self.log("🔍 正在按配方条件检索资产...", True); self.app.ui_call(lambda: self._alive and (self.pb.setValue(10), apply_pb_theme(self.pb, self.app, False)))
        in_p = tuple(x.strip().lower() for x in sc.get("包含前缀", "").split(",") if x.strip())
        feat = sc.get("包含特征", "").encode("utf-8")
        def _wk():
            uas, found = _collect_uasset_targets(src_dir, roots, in_p, self.log), []
            tot = max(1, len(uas))
            for idx, fp in enumerate(uas):
                if not self._alive: return
                if idx % 80 == 0: self.app.ui_call(lambda p=10 + int((idx / tot) * 85): self._alive and self.pb.setValue(p))
                try:
                    lfp = to_win_long_path(fp)
                    if os.path.getsize(lfp) <= 3 * 1024 * 1024 and (not feat or feat in open(lfp, "rb").read()): found.append((os.path.relpath(fp, src_dir), fp))
                except Exception: pass
            found.sort(key=lambda x: x[0].lower()); self.app.ui_call(lambda: self._alive and self._apply_scan_results(found, silent=False))
        threading.Thread(target=_wk, daemon=True).start()

    def _fill_tbl_rows(self, items: list, start_r: int, amp: dict):
        for idx, (rel, fp) in enumerate(items):
            r = start_r + idx; bn = os.path.splitext(os.path.basename(fp))[0]
            cn = amp.get(bn.lower()) or next((v for k, v in amp.items() if k in bn.lower()), "")
            it0 = QTableWidgetItem(f"{bn}  [{cn}]" if cn else bn); it0.setData(Qt.UserRole, (rel, fp))
            self.tbl.setItem(r, 0, it0); self.tbl.setItem(r, 1, QTableWidgetItem(rel))

    def _apply_scan_results(self, found: list, silent: bool = False):
        self._pre_scanned = list(found); amp = self.recipe.get("名称映射", {})
        vis_rows = max(32, self.tbl.viewport().height() // max(1, round(30 * _ui_ratio())) + 8)
        first_n = min(vis_rows, len(found))
        self.tbl.setUpdatesEnabled(False)
        try:
            self.tbl.clearContents(); self.tbl.setRowCount(first_n)
            self._fill_tbl_rows(found[:first_n], 0, amp)
            if hasattr(self.tbl, "_once_fitted_cols"): self.tbl._once_fitted_cols.clear()
            self._filter_table(self.ent_filter.text()); self.tbl.apply_col_schema()
        finally:
            self.tbl.setUpdatesEnabled(True)
        if len(found) > first_n:
            def _append_rest(fl=list(found[first_n:]), a=dict(amp), fn=first_n):
                if not self._alive or self.tbl.rowCount() != fn: return
                self.tbl.setUpdatesEnabled(False)
                try:
                    self.tbl.setRowCount(fn + len(fl)); self._fill_tbl_rows(fl, fn, a); self._filter_table(self.ent_filter.text())
                finally:
                    self.tbl.setUpdatesEnabled(True)
            QTimer.singleShot(510, _append_rest)
        self.pb.setValue(100 if found else 0); apply_pb_theme(self.pb, self.app, bool(found))
        self.busy = False; self.btn_scan.setEnabled(True); self.btn_run.setEnabled(True)
        if (fv := next((r for r in range(first_n) if not self.tbl.isRowHidden(r)), -1)) >= 0:
            if not self.tbl.selectionModel().selectedRows(): self.tbl.selectRow(fv)
            QTimer.singleShot(495, lambda: self._alive and self._on_sel_preview())
        if not silent: msg = f"✅ 扫描完成！共匹配 {len(found)} 个目标资产。"; self.app.beep("ok" if found else "warn"); self.app.toast(msg, "ok" if found else "warn", 2200); self.log(msg)
        elif found: self.log(f"⚡ 预扫描已就绪：共命中 {len(found)} 个目标资产。", True)
    def _filter_table(self, kw: str):
        kw = kw.strip().lower()
        for r in range(self.tbl.rowCount()): self.tbl.setRowHidden(r, bool(kw) and kw not in f"{self.tbl.item(r, 0).text()} {self.tbl.item(r, 1).text()}".lower())

    def _match_rules(self, bn: str) -> list:
        bl = bn.lower()
        return [r for r in self.recipe["规则"] if not r[3] or (r[3].startswith("!") and not any(k.strip().lower() in bl for k in r[3][1:].split(","))) or (not r[3].startswith("!") and r[3].lower() in bl)]

    def _on_sel_preview(self):
        if self.busy or not (rows := sorted({i.row() for i in self.tbl.selectionModel().selectedRows() if not self.tbl.isRowHidden(i.row())})): return
        rel_p, src_fp = self.tbl.item(rows[-1], 0).data(Qt.UserRole); bn = os.path.basename(src_fp)
        ue_cli, usm = to_cli_ue(resolve_home_param(self.app, META["名称"], "目标UE版本", "打包引擎")), resolve_home_param(self.app, META["名称"], "全局符号字典", "全局符号字典")
        self.log(f"🔎 正在解析【{bn}】...", True)
        def _wk():
            try:
                if not isinstance(jd := _load_uasset_json(src_fp, ue_cli, usm, find_tool_exe("AssetDiff") or resolve_tool_with_cfg(self.app, "UAssetGUI"), True, pooled=True), dict): self.log("❌ 预览解析失败"); return
                if callable(ns_prev := self.recipe.get("_ns", {}).get("preview")):
                    api = RecipeScriptAPI(self, ue_cli, usm, jdata=jd, rel_p=rel_p, src_fp=src_fp); act_k, det, hits = ns_prev(api)
                    def _ui_sc():
                        if not self._alive: return
                        self.param_values.update(det or {}); self._rebuild_right_params(act_k, api._title or f"🎯 {bn} 专属可调项:")
                        for kp, ph in api._placeholders.items(): hasattr(wp := self.param_widgets.get(kp), "setPlaceholderText") and wp.setPlaceholderText(ph)
                        for kl, lt in api._labels.items(): kl in self.param_labels and self.param_labels[kl].setText(f"{lt}:")
                    self.app.ui_call(_ui_sc); self.log("\n".join([f"📦 {bn} 原始属性明细:"] + (list(hits) or ["⚠ 未检测到目标属性"])), True); return
            except Exception: self.log(f"❌ 预览脚本异常:\n{traceback.format_exc()}"); return
            m_rules = self._match_rules(bn); p2k = {r[1]: (r[0], r[2]) for r in m_rules}; act_k, hits, det = set(), [], {}
            for r in m_rules: r[0].startswith("补充枚举:") and (act_k.add(r[2]), hits.append(f"• {r[1]} = <执行时自动注入> ({r[0]} ➔ {r[2]})"))
            def _wp(o):
                if isinstance(o, dict) and (nm := o.get("Name")) in p2k:
                    val = o.get("Value")
                    if isinstance(val, list) and val and isinstance(val[0], dict) and isinstance(val[0].get("Value"), dict) and {"X", "Y", "Z"}.issubset(val[0]["Value"].keys()):
                        act, pk = p2k[nm]; vd = val[0]["Value"]; vs = f"({vd['X']:g}, {vd['Y']:g}, {vd['Z']:g})"; act_k.add(pk); (act == "设为" and pk not in det) and det.__setitem__(pk, vs); hits.append(f"• {nm} = {vs} ({act} ➔ {pk})")
                    elif isinstance(val, (int, float, bool, str)):
                        act, pk = p2k[nm]; act_k.add(pk); (act in ("设为", "补充枚举") and pk not in det) and det.__setitem__(pk, val); hits.append(f"• {nm} = {val} ({act} ➔ {pk})")
                elif isinstance(o, dict): [_wp(v) for v in o.values()]
                elif isinstance(o, list): [_wp(x) for x in o]
            _wp(jd); self.app.ui_call(lambda: self._alive and (self.param_values.update(det), self._rebuild_right_params(act_k, f"🎯 {bn} 专属可调项:")))
            self.log("\n".join([f"📦 {bn} 原始属性明细:"] + (hits or ["⚠ 该资产未显式存储目标属性"])), True)
        threading.Thread(target=_wk, daemon=True).start()

    def _build_engine_ops(self, jdata: dict, params: dict, asset_name: str = "") -> list:
        ops, hit, rules_u = [], set(), self._match_rules(asset_name)
        def _walk(o, exp_nm: str):
            if isinstance(o, dict):
                nm = o.get("Name")
                for act, tp, ve, _ in rules_u:
                    if nm == tp:
                        rv = params.get(ve, ve)
                        if str(rv).strip() in ("", "继承原版"): continue
                        ov = o.get("Value")
                        if isinstance(ov, list) and ov and isinstance(ov[0], dict) and isinstance(ov[0].get("Value"), dict) and {"X", "Y", "Z"}.issubset(ov[0]["Value"].keys()):
                            pts = [p.strip() for p in str(rv).strip("()[]{} ").replace("，", ",").split(",") if p.strip()]
                            if len(pts) == 3:
                                vd = ov[0]["Value"]; cur_s = f"({vd['X']:g}, {vd['Y']:g}, {vd['Z']:g})"; new_s = f"({float(pts[0]):g}, {float(pts[1]):g}, {float(pts[2]):g})"
                                ops.append({"kind": "vector", "row_idx": -1, "prop": tp, "cur_val": cur_s, "new_val": new_s, "obj_name": exp_nm}); hit.add(tp)
                        elif isinstance(ov, (int, float, bool, str)):
                            is_i = "IntProperty" in str(o.get("$type", ""))
                            if act == "乘以" and isinstance(ov, (int, float)) and not isinstance(ov, bool):
                                nv = int(round(ov * float(rv))) if is_i else round(ov * float(rv), 4)
                                ops.append({"kind": "scalar", "row_idx": -1, "prop": tp, "cur_val": str(ov), "new_val": str(nv), "obj_name": exp_nm}); hit.add(tp)
                            elif act == "设为":
                                nv = (str(rv).lower() in ("true", "1", "yes")) if isinstance(ov, bool) else (int(round(float(rv))) if (is_i and not isinstance(ov, str)) else (float(rv) if isinstance(ov, float) else str(rv).strip()))
                                ops.append({"kind": "scalar", "row_idx": -1, "prop": tp, "cur_val": str(ov), "new_val": str(nv), "obj_name": exp_nm}); hit.add(tp)
                for k, v in o.items(): k != "Name" and _walk(v, exp_nm)
            elif isinstance(o, list): [_walk(it, exp_nm) for it in o]
        for exp in jdata.get("Exports", []): _walk(exp.get("Data", []), str(exp.get("ObjectName", "")).strip())
        sp_map = {"删除属性": {"kind": "scalar", "row_idx": -1, "cur_val": "", "new_val": "<新版已删除>"}, "移植数据表": {"kind": "special", "sp_tier": 3, "sp_type": "S03_DataTable", "prop": "__RAW_TABLE__"}, "移植蓝图函数": {"kind": "kismet", "sp_tier": 3, "prop": "__KISMET_FUNC__"}, "克隆子组件": {"kind": "special", "sp_tier": 2, "sp_type": "S08_SubObjArrayClone", "sp_action": "CLONE_PARENT_ARRAY"}, "移植新增组件": {"kind": "special", "sp_tier": 3, "prop": "__EXPORT_NODE__"}, "整套覆盖": {"kind": "special", "sp_tier": 4, "sp_action": "WHOLE_FILE_COVER", "prop": "__WHOLE_MOD_FILE__"}}
        for act, tp, ve, _ in rules_u:
            rv = str(params.get(ve, ve)).strip()
            if act in ("新增词条", "删除词条") and rv: ops.append({"kind": "term", "act": "add" if act == "新增词条" else "del", "row_idx": -1, "prop": tp, "target_fp": rv})
            elif act == "替换词条" and "->" in rv and all(x.strip() for x in rv.partition("->")[::2]):
                p1, _, p2 = rv.partition("->"); ops.append({"kind": "term", "act": "rep", "row_idx": -1, "prop": tp, "target_fp": p1.strip(), "new_fp": p2.strip()})
            elif act in sp_map:
                d = dict(sp_map[act]); d.setdefault("prop", tp); d["obj_name"] = tp; act == "克隆子组件" and d.__setitem__("parent_prop", tp); ops.append(d)
            elif act.startswith("补充枚举:") and tp not in hit:
                en = str(jdata.get("Exports", [{}])[0].get("ObjectName", "")).strip()
                nd = {"$type": "UAssetAPI.PropertyTypes.Objects.EnumPropertyData, UAssetAPI", "EnumType": act.split(":", 1)[1].strip(), "InnerType": None, "Name": tp, "ArrayIndex": 0, "IsZero": False, "PropertyTagFlags": "None", "PropertyTypeName": None, "PropertyTagExtensions": "NoExtension", "Value": rv}
                ops.append({"kind": "special", "sp_action": "ADD_PROP", "row_idx": -1, "prop": tp, "new_val": rv, "raw_new": nd, "obj_name": en})
        return ops
    def on_run(self):
        if self.busy: return
        if not (rows := sorted({i.row() for i in self.tbl.selectionModel().selectedRows() if not self.tbl.isRowHidden(i.row())})):
            self.log("⚠ 请先选中至少一个目标资产！", True); self.app.beep("warn"); self.app.toast("⚠ 请先选中至少一个目标资产", "warn", 2200); return
        hp = self.app.shared.get("home_page"); ue_cli = to_cli_ue(resolve_home_param(self.app, META["名称"], "目标UE版本", "打包引擎"))
        usm, make_bak = resolve_home_param(self.app, META["名称"], "全局符号字典", "全局符号字典"), bool(self.app.get("高级修改", "默认生成快照", True))
        for kw, wo in getattr(self, "param_widgets", {}).items():
            if isinstance(wo, QLineEdit): self.param_values[kw] = wo.text().strip()
            elif isinstance(wo, QDoubleSpinBox): self.param_values[kw] = wo.value()
            elif isinstance(wo, QComboBox): self.param_values[kw] = wo.currentText().strip()
        _, dst_ws = self._get_dirs(); params, targets = dict(self.param_values), [self.tbl.item(r, 0).data(Qt.UserRole) for r in rows]
        self.busy = True; self.btn_scan.setEnabled(False); self.btn_run.setEnabled(False)
        self.log(f"🚀 开始执行配方【{self.recipe['信息'].get('名称', '')}】...", True); self.app.ui_call(lambda: self._alive and (self.pb.setValue(10), apply_pb_theme(self.pb, self.app, False)))
        def _wk():
            ok_n = 0
            try:
                if callable(ns_run := self.recipe.get("_ns", {}).get("run")): ok_n = int(ns_run(RecipeScriptAPI(self, ue_cli, usm, dst_ws, make_bak, targets)) or 0)
                else:
                    eng = UAssetPatchEngine(self)
                    def _res(dk, aq): hd = hp.dirs.get(dk, "") if (dk != "02_MOD解包" and hp and hasattr(hp, "dirs")) else ""; return next((c for c in (os.path.join(hd, aq), os.path.join(hd, os.path.basename(aq))) if hd and aq and os.path.isfile(to_win_long_path(c))), "")
                    ctx = {"ue_cli": ue_cli, "usm_p": usm, "gui_exe": "", "make_bak": make_bak, "allow_whole": True, "dual_json": True, "lcs_align": True, "schema_merge": True, "entropy_guard": True, "cross_remap": True, "resolve_asset_fn": _res}
                    for rel_p, src_fp in targets:
                        if not self._alive: return
                        out_u = os.path.join(dst_ws, rel_p); base_u = out_u if os.path.isfile(to_win_long_path(out_u)) else src_fp
                        if not isinstance(jd := _load_uasset_json(base_u, ue_cli, usm, find_tool_exe("AssetDiff") or resolve_tool_with_cfg(self.app, "UAssetGUI"), True, pooled=True), dict): continue
                        if ops := self._build_engine_ops(jd, params, os.path.basename(src_fp)):
                            if not os.path.isfile(to_win_long_path(out_u)): copy_asset_bundle(os.path.splitext(src_fp)[0], os.path.splitext(out_u)[0], overwrite=False)
                            rec_w = [{"ap": rel_p, "ua_fp": out_u, "exp_idx": 1, "obj_name": "", "ops": ops}]
                            st, _, _, _, lg = process_file_group(eng, out_u, rec_w, 1, ctx)
                            if st == "hard": st, _, _, _, lg = process_file_group(eng, out_u, rec_w, 2, ctx)
                            if lg: self.log(lg)
                            if st == "ok": ok_n += 1
                        else: self.log(f"    ⚠ 跳过 {os.path.basename(src_fp)}: 未匹配可修改属性")
            except Exception: self.log(f"❌ 异常:\n{traceback.format_exc()}")
            finally:
                def _done():
                    if not self._alive: return
                    self.busy = False; self.btn_scan.setEnabled(True); self.btn_run.setEnabled(True); self.pb.setValue(100 if ok_n else 0); apply_pb_theme(self.pb, self.app, bool(ok_n))
                    msg = f"🎉 执行完毕！成功写入 {ok_n} 项修改至「03_打包工作区」" if ok_n else "⚠ 执行结束，未写入任何修改"
                    self.log("\n" + msg); (hp.refresh() if hp and hasattr(hp, "refresh") else None)
                    self.app.emit("ws_files_changed"); self.app.beep("ok" if ok_n else "warn"); self.app.toast(msg, "ok" if ok_n else "warn", 2600)
                self.app.ui_call(_done)
        threading.Thread(target=_wk, daemon=True).start()

def _collect_uasset_targets(src_dir: str, roots: list, in_p: tuple, log_fn=None) -> list:
    uas = []
    try:
        idx_map = build_or_load_src_index(src_dir, use_cache=True, log_fn=log_fn) or {}
        r_norms = tuple(os.path.normcase(os.path.abspath(rt)) for rt in roots)
        for stem_l, rel_list in idx_map.items():
            if in_p and not any((stem_l == p[:-7] if p.endswith(".uasset") else stem_l.startswith(p)) for p in in_p): continue
            for rb in rel_list:
                fp_c = os.path.join(src_dir, rb + ".uasset")
                if any(os.path.normcase(os.path.abspath(fp_c)).startswith(rn) for rn in r_norms) and os.path.isfile(to_win_long_path(fp_c)):
                    uas.append(fp_c)
    except Exception:
        uas = []
    if not uas:
        for rt in roots:
            if not os.path.isdir(lrt := to_win_long_path(rt)): continue
            for r, _, fs in os.walk(lrt):
                for f in fs:
                    if f.lower().endswith(".uasset") and (not in_p or os.path.splitext(f)[0].lower().startswith(in_p)):
                        uas.append(os.path.join(r, f))
    return uas

class _WorkshopFlipOverlay(QWidget):
    def __init__(self, parent, pm_bg, pm_c, pm_p, r0, r1, rev, on_done):
        super().__init__(parent)
        self.pm_bg, self.pm_c, self.pm_p, self.r0, self.r1, self.rev, self.on_done, self.t0, self.dur = pm_bg, pm_c, pm_p, r0, r1, rev, on_done, time.perf_counter(), 0.48
        self.setGeometry(parent.rect()); self.setAttribute(Qt.WA_TransparentForMouseEvents); self.show(); self.raise_()
        self.tm = QTimer(self); self.tm.timeout.connect(self._step); self.tm.start(14)
    def _step(self):
        if (time.perf_counter() - self.t0) >= self.dur: self.tm.stop(); self.hide(); self.deleteLater(); callable(self.on_done) and self.on_done(); return
        self.update()
    def paintEvent(self, _):
        raw = min(1.0, (time.perf_counter() - self.t0) / self.dur); t = (16.0 * raw ** 5) if raw < 0.5 else (1.0 - (-2.0 * raw + 2.0) ** 5 / 2.0)
        p = QPainter(self); p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform); p.drawPixmap(0, 0, self.pm_bg)
        u = (1.0 - t) if self.rev else t; ang = u * 180.0; sb = ang >= 90.0; lf = 1.0 + 0.04 * math.sin(math.pi * u)
        rw, rh = (self.r0.width() + (self.r1.width() - self.r0.width()) * u) * lf, (self.r0.height() + (self.r1.height() - self.r0.height()) * u) * lf
        tr = QTransform(); tr.translate(self.r0.x() + (self.r1.x() - self.r0.x()) * u + rw / (2 * lf), self.r0.y() + (self.r1.y() - self.r0.y()) * u + rh / (2 * lf)); tr.rotate((ang - 180.0) if sb else ang, Qt.YAxis); p.setTransform(tr)
        p.drawPixmap(QRectF(-rw * 0.5, -rh * 0.5, rw, rh).toRect(), self.pm_p if sb else self.pm_c); p.end()
class _HoverScrollDesc(QWidget):
    def __init__(self, text: str, parent=None):
        super().__init__(parent)
        self._txt, self._off, self._hold = str(text or ""), 0.0, 0
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self._tm = QTimer(self); self._tm.setTimerType(Qt.CoarseTimer); self._tm.timeout.connect(self._tick)
    def _max_scroll(self) -> float:
        if self.width() <= 4 or self.height() <= 4: return 0.0
        br = self.fontMetrics().boundingRect(0, 0, self.width(), 4096, Qt.TextWordWrap | Qt.AlignLeft | Qt.AlignTop, self._txt)
        return max(0.0, float(br.height() - self.height() + 2))
    def start_scroll(self):
        if self._max_scroll() > 1.0:
            self._off, self._hold = 0.0, 12
            if not self._tm.isActive(): self._tm.start(30)
    def stop_scroll(self):
        self._tm.stop(); self._off, self._hold = 0.0, 0; self.update()
    def _tick(self):
        mx = self._max_scroll()
        if mx <= 1.0: self.stop_scroll(); return
        if self._hold > 0: self._hold -= 1; return
        self._off += 0.55
        if self._off >= mx:
            self._off = mx; self._hold = -28
        elif self._hold < 0:
            self._hold += 1
            if self._hold == 0: self._off, self._hold = 0.0, 14
        self.update()
    def paintEvent(self, _):
        p = QPainter(self); fm = self.fontMetrics(); lh = max(1, fm.lineSpacing())
        vis_h = (self.height() // lh) * lh if self._off == 0.0 else self.height()
        p.setClipRect(0, 0, self.width(), max(lh, vis_h))
        p.setPen(self.palette().color(self.foregroundRole()))
        p.drawText(QRectF(0, -self._off, self.width(), 4096), Qt.TextWordWrap | Qt.AlignLeft | Qt.AlignTop, self._txt)
        if self._off == 0.0 and self._max_scroll() > 1.0 and vis_h >= lh:
            p.fillRect(QRectF(max(0, self.width() - 22), vis_h - lh, 22, lh), self.parentWidget().palette().window() if self.parentWidget() else Qt.transparent)
            p.drawText(QRectF(max(0, self.width() - 18), vis_h - lh, 18, lh), Qt.AlignRight | Qt.AlignVCenter, "…")
        p.end()

class _RecipeCard(QFrame):
    clicked = Signal(dict, object)
    menu_req = Signal(dict, object)
    def __init__(self, rec: dict, r: float, parent=None):
        super().__init__(parent)
        self.rec = rec; self._desc_w = None; self.setObjectName("RecipeCard"); self.setCursor(Qt.PointingHandCursor); self.setAttribute(Qt.WA_StyledBackground, True)
        cl = QVBoxLayout(self); cl.setContentsMargins(round(10*r), round(10*r), round(10*r), round(10*r)); cl.setSpacing(round(7*r))
        info = rec["信息"]; nm, cat, desc = info.get("名称", os.path.basename(rec["file"])), info.get("分类", "通用"), info.get("说明", "")
        for o_nm, items in (("CardHdr", [(nm, "CardTitle"), (f"🏷 {cat}", "CatBadge")]), ("CardBody", [(desc, "CardDesc")])):
            bx = QFrame(self); bx.setObjectName(o_nm); bx.setAttribute(Qt.WA_TransparentForMouseEvents, True); bl = QVBoxLayout(bx); bl.setContentsMargins(9, 6, 9, 6); bl.setSpacing(3)
            for tx, ob in items:
                if ob == "CardDesc":
                    lb = _HoverScrollDesc(tx, bx); lb.setObjectName(ob); self._desc_w = lb
                else:
                    lb = QLabel(tx, bx); lb.setObjectName(ob); lb.setAttribute(Qt.WA_TransparentForMouseEvents, True)
                bl.addWidget(lb)
            cl.addWidget(bx, 1 if o_nm == "CardBody" else 0)
    def enterEvent(self, ev):
        if self._desc_w: self._desc_w.start_scroll()
        super().enterEvent(ev)
    def leaveEvent(self, ev):
        if self._desc_w: self._desc_w.stop_scroll()
        super().leaveEvent(ev)
    def mousePressEvent(self, ev):
        if ev.button() == Qt.LeftButton: self.clicked.emit(self.rec, self)
        elif ev.button() == Qt.RightButton: self.menu_req.emit(self.rec, ev.globalPosition().toPoint())
        super().mousePressEvent(ev)
class WorkshopHub(QWidget):
    def __init__(self, app):
        super().__init__()
        self.app, self.recipe_cards, self._alive, self._built, self.work_page, self._pre_cache = app, [], True, True, None, {}
        self.stack = QStackedWidget(self); lay = QVBoxLayout(self); lay.setContentsMargins(0, 0, 0, 0); lay.addWidget(self.stack)
        self.home_w = QWidget(self.stack); self._build_home(); self.stack.addWidget(self.home_w); self.stack.setCurrentIndex(0); self.setAcceptDrops(True); self.reload_recipes()
    def dragEnterEvent(self, ev):
        if any(p.lower().endswith(".txt") or os.path.isdir(to_win_long_path(p)) for p in extract_mime_paths(ev.mimeData())): ev.acceptProposedAction()
    def dropEvent(self, ev):
        txts = [p for p in extract_mime_paths(ev.mimeData()) if os.path.isfile(to_win_long_path(p)) and p.lower().endswith(".txt")]
        for p in extract_mime_paths(ev.mimeData()):
            if os.path.isdir(to_win_long_path(p)): txts.extend(os.path.join(r, f) for r, _, fs in os.walk(to_win_long_path(p)) for f in fs if f.lower().endswith(".txt"))
        if not txts: return
        os.makedirs(to_win_long_path(RECIPE_DIR), exist_ok=True); ok_n, errs = 0, []
        for fp in txts:
            bn = os.path.basename(fp)
            try:
                rec = parse_recipe_txt(fp)
                if not rec.get("信息", {}).get("名称") and not rec.get("脚本") and not rec.get("规则"): errs.append(f"{bn}: 缺少有效配方节"); continue
                dst = os.path.join(RECIPE_DIR, bn)
                if os.path.abspath(fp).lower() != os.path.abspath(dst).lower():
                    if os.path.isfile(to_win_long_path(dst)) and not ask_yes_no_sync("覆盖配方确认", f"工坊中已存在配方【{bn}】，是否覆盖更新？", self): continue
                    shutil.copy2(to_win_long_path(fp), to_win_long_path(dst))
                ok_n += 1
            except Exception as ex: errs.append(f"{bn}: {ex}")
        if ok_n: self.reload_recipes()
        if msg := (f"✅ 成功校验并热安装 {ok_n} 个配方！" if ok_n and not errs else (f"⚠ 成功 {ok_n} 个，失败 {len(errs)} 个（{errs[0]}）" if errs else "")):
            self.app.beep("ok" if not errs else "warn"); self.app.toast(msg, "ok" if not errs else "warn", 2800)
        ev.acceptProposedAction()
    def _on_card_menu(self, rec: dict, gpos):
        fp = rec.get("file", ""); bn = os.path.basename(fp); nm = rec.get("信息", {}).get("名称", bn)
        m = ThemedMenu(self)
        act_edit = m.addAction("✏️ 编辑配方")
        act_ref = m.addAction("🔄 刷新列表")
        m.addSeparator()
        act_del = m.addAction("🗑️ 删除配方")
        if bn == "标准配方开发示例模板.txt": act_del.setEnabled(False)
        chosen = m.exec(gpos)
        if chosen == act_edit and os.path.isfile(to_win_long_path(fp)):
            os.startfile(clean_path(fp))
        elif chosen == act_ref:
            self.reload_recipes(); self.app.toast("✅ 配方列表已刷新", "ok", 1600)
        elif chosen == act_del and os.path.isfile(to_win_long_path(fp)):
            if ask_yes_no_sync("删除配方确认", f"确定要删除配方【{nm}】({bn}) 吗？\n删除后将从硬盘移除该文件。", self):
                try:
                    os.remove(to_win_long_path(fp))
                    if self.work_page and hasattr(self.work_page, "_recipe_cache"): self.work_page._recipe_cache.pop(fp, None)
                    self.reload_recipes(); self.app.beep("ok"); self.app.toast(f"🗑️ 已删除配方: {nm}", "ok", 2000)
                except Exception as ex:
                    self.app.error(f"删除失败: {ex}")
    def contextMenuEvent(self, ev):
        if self.stack.currentIndex() == 0:
            m = ThemedMenu(self)
            a_ref = m.addAction("🔄 刷新列表")
            a_dir = m.addAction("📂 打开工坊目录")
            ch = m.exec(ev.globalPos())
            if ch == a_ref: self.reload_recipes(); self.app.toast("✅ 配方列表已刷新", "ok", 1600)
            elif ch == a_dir: os.makedirs(to_win_long_path(RECIPE_DIR), exist_ok=True); os.startfile(clean_path(RECIPE_DIR))
    def showEvent(self, ev): super().showEvent(ev); self._filter_cards(self.ent_hub_search.text())
    def resizeEvent(self, ev): super().resizeEvent(ev); self._filter_cards(self.ent_hub_search.text())
    def _stop_flip_anim(self):
        if (ov := getattr(self, "_flip_ov", None)) is not None:
            try: ov.tm.stop(); ov.hide(); ov.deleteLater()
            except Exception: pass
            self._flip_ov = None
        self._flipping = False

    def _open_recipe(self, rec: dict, card=None):
        if getattr(self, "_flipping", False):
            if self.stack.currentIndex() != 0: return
            self._stop_flip_anim()
        self._flipping = True
        try:
            if self.work_page is None:
                self.work_page = RecipeWorkPage(self.app, self._back_to_hub)
                self.stack.addWidget(self.work_page)
            self.work_page.resize(self.stack.size())
            self.work_page.load_recipe(rec, self._pre_cache.get(rec["file"]))
            if self.work_page.layout(): self.work_page.layout().invalidate(); self.work_page.layout().activate()
            if card is not None and card.isVisible():
                self._last_card, self._last_pm = card, card.grab()
                cr = self._last_rect = QRect(card.mapTo(self.stack, QPoint(0, 0)), card.size())
                bg = self.home_w.grab(); bp = QPainter(bg); bp.fillRect(cr, self.home_w.palette().window().color()); bp.end()
                self.stack.setCurrentWidget(self.work_page); self.work_page.show()
                self._flip_ov = _WorkshopFlipOverlay(self.stack, bg, self._last_pm, self.work_page.grab(), cr, self.stack.rect(), False, lambda: setattr(self, "_flipping", False)); QTimer.singleShot(520, lambda: setattr(self, "_flipping", False))
            else:
                self.stack.setCurrentWidget(self.work_page); self.work_page.show(); self._flipping = False
        except Exception as ex:
            self._flipping = False; self.app.error(f"打开配方失败: {ex}\n{traceback.format_exc()}")
    def _back_to_hub(self):
        if self.stack.currentIndex() == 0: return
        if getattr(self, "_flip_ov", None) is not None:
            try: self._flip_ov.tm.stop(); self._flip_ov.hide(); self._flip_ov.deleteLater()
            except Exception: pass
            self._flip_ov = None
        self._flipping = True; pp = self.work_page.grab(); self.stack.setCurrentIndex(0); self.home_w.resize(self.stack.size()); co = getattr(self, "_last_card", None)
        cr = QRect(co.mapTo(self.stack, QPoint(0, 0)), co.size()) if (co and co.isVisible()) else getattr(self, "_last_rect", self.stack.rect())
        bg = self.home_w.grab(); bp = QPainter(bg); bp.fillRect(cr, self.home_w.palette().window().color()); bp.end()
        self._flip_ov = _WorkshopFlipOverlay(self.stack, bg, co.grab() if (co and co.isVisible()) else getattr(self, "_last_pm", pp), pp, cr, self.stack.rect(), True, lambda: setattr(self, "_flipping", False))
        QTimer.singleShot(520, lambda: setattr(self, "_flipping", False))
    def _compile_pasted_recipe(self, name: str, cat: str, scan_dir: str, raw_txt: str) -> str:
        params, rules, name_map, prefixes, lbl2key, used_keys = [], [], {}, [], {}, set()
        acts = ('设为', '乘以', '删除属性', '新增词条', '删除词条', '替换词条')
        for raw in raw_txt.splitlines():
            s = raw.strip().replace(chr(65372), '|').replace(chr(65309), '=').lstrip('-*0123456789.) \t')
            if not s or s.startswith(('[', chr(96)*3)): continue
            if s.startswith(('#', ';')):
                s2 = s.replace(chr(65306), ':').replace(chr(65288), '(').replace(chr(65289), ')')
                if ':' in s2 and '(' in s2 and s2.endswith(')'):
                    rhs = s2.split(':', 1).pop().strip()
                    cn, stem = rhs.rsplit('(', 1)
                    if stem[:-1].strip(): name_map[stem[:-1].strip().lower()] = cn.strip()
                continue
            if '|' in s and s.split('|', 1).pop(0).strip() in acts:
                pts = [x.strip() for x in s.split('|')]
                if len(pts) >= 3:
                    act_s, prop_s, ref_s = pts.pop(0), pts.pop(0), pts.pop(0)
                    flt = pts.pop(0) if pts else ''
                    rules.append((act_s, prop_s, lbl2key.get(ref_s, ref_s), flt))
                    for st in (x.strip() for x in flt.lstrip('!').split(',') if x.strip()):
                        fu = st if st.lower().endswith('.uasset') else st + '.uasset'
                        if fu not in prefixes: prefixes.append(fu)
            elif '=' in s:
                kr, v = [x.strip() for x in s.split('=', 1)]
                pts = [x.strip() for x in v.split('|')]
                pt = (pts.pop(0) if pts else 'text').lower()
                pl = pts.pop(0) if pts else kr
                pc = pl.split('(').pop(0).split(chr(65288)).pop(0).strip() or kr
                k, i = kr, 2
                while k in used_keys: k, i = f'{kr}_{i}', i + 1
                used_keys.add(k); lbl2key.setdefault(pc, k); lbl2key.setdefault(pl, k)
                params.append(f'{k} = select:继承原版,true,false | {pc} | 继承原版' if pt in ('bool', 'boolean') else f'{k} = text | {pc} | ')
        if not params or not rules:
            raise ValueError('未能识别到有效的参数或规则行')
        cat_s, pfx_s = cat or '自定义专项', ', '.join(prefixes)
        ls = ['[信息]', f'名称 = {name}', f'分类 = {cat_s}', '说明 = 自动生成专项配方（支持回显原版值、留空恢复原版）', '', '[扫描]', '自动扫描 = true', f'目录 = {scan_dir}', f'包含前缀 = {pfx_s}', '默认筛选 = ', '']
        if name_map: ls += ['[名称映射]'] + [f'{k} = {v}' for k, v in name_map.items()] + ['']
        return chr(10).join(ls + ['[参数]'] + params + ['', '[规则]'] + [' | '.join(r) for r in rules] + [''])
    def _show_paste_gen_dialog(self):
        r, tp = _ui_ratio(), _get_host_palette(self)
        dlg = QDialog(self); dlg.setWindowTitle("📋 创建配方 · 粘贴文本自动生成"); dlg.resize(round(700*r), round(560*r))
        dlg.setStyleSheet(f"QDialog{{background:{tp['bg']};color:{tp['fg']};}} QLineEdit,QPlainTextEdit{{background:{tp['card']};color:{tp['fg']};border:1px solid {tp['border']};border-radius:6px;padding:6px;}}")
        vl = QVBoxLayout(dlg); vl.setContentsMargins(round(14*r), round(14*r), round(14*r), round(14*r)); vl.setSpacing(round(8*r))
        r_tip = QHBoxLayout()
        lb_tip = QLabel("💡 请按下面格式粘贴配方；如果不懂，可以把文件转成 JSON 格式丢给 AI，让它按下方示例格式生成可修改项：", dlg); lb_tip.setWordWrap(True); lb_tip.setStyleSheet(f"color:{tp['sub']};font-size:{round(12*r)}px;")
        b_cp = StyledActionBtn("📄 复制AI示例模板", {**{"bg": tp["btn_bg"], "hover": tp.get("btn_hover") or tp["bg"], "fg": tp["fg"], "sub": tp["sub"], "bd": tp["border"], "border_width": tp.get("border_width", 1.2)}, **(tp.get("step2") if isinstance(tp.get("step2"), dict) else {})}, height=round(28*r)); b_cp.setFixedWidth(round(162*r))
        demo_fmt = "# === 资产中文名：冲击战斧 (Grenade_Axe) ===\n冲击战斧携带上限 = int | 最大携带数量 | 8\n冲击战斧存在时间 = float | 未命中后留存时间(秒) | 9999.0\n触地即爆开关 = bool | 触地或碰怪即爆 | false\n碰撞箱三维尺寸 = vector | 碰撞箱XYZ尺寸 | (8.0, 6.0, 30.0)\n\n# === 修改规则（类型仅限 int/float/bool/vector，第4列可留空） ===\n设为 | MaxGrenades | 冲击战斧携带上限 | Grenade_Axe\n设为 | Duration | 冲击战斧存在时间 | Grenade_Axe\n设为 | ExplodeOnImpact | 触地即爆开关 | Grenade_Axe\n设为 | BoxExtent | 碰撞箱三维尺寸 | Grenade_Axe"
        b_cp.clicked.connect(lambda: (QApplication.clipboard().setText("请帮我分析这份 UAsset 转换出来的 JSON 文件，提取可修改的核心属性，并严格按照以下格式输出配方（不要包含多余解释）：\n\n" + demo_fmt), self.app.toast("✅ 已复制发给 AI 的标准示例模板！", "ok", 2200)))
        r_tip.addWidget(lb_tip, 1); r_tip.addWidget(b_cp); vl.addLayout(r_tip)
        r_top = QHBoxLayout()
        ed_nm = QLineEdit(dlg); ed_nm.setPlaceholderText("输入配方卡片名称（如：冲击战斧专项）")
        ed_cat = QLineEdit("职业与装备", dlg); ed_cat.setFixedWidth(round(130*r))
        ed_dir = QLineEdit(dlg); ed_dir.setPlaceholderText("限定子目录(留空全局扫描)"); ed_dir.setFixedWidth(round(210*r))
        r_top.addWidget(ed_nm, 1); r_top.addWidget(ed_cat); r_top.addWidget(ed_dir); vl.addLayout(r_top)
        lb_ex = QLabel("📌 标准格式示例（可直接选中复制，或点右上角一键复制发给 AI）：", dlg); lb_ex.setStyleSheet(f"color:{tp['sub']};font-size:{round(12*r)}px;")
        ed_demo = QPlainTextEdit(demo_fmt, dlg); ed_demo.setReadOnly(True); ed_demo.setFixedHeight(round(156*r))
        lb_in = QLabel("✍️ 在下方粘贴你的配方内容：", dlg); lb_in.setStyleSheet(f"color:{tp['fg']};font-weight:bold;font-size:{round(12*r)}px;")
        ed_raw = QPlainTextEdit(dlg); ed_raw.setPlaceholderText("在此处 Ctrl+V 粘贴 AI 生成或整理好的配方文本...")
        vl.addWidget(lb_ex); vl.addWidget(ed_demo); vl.addWidget(lb_in); vl.addWidget(ed_raw, 1)
        fb = {"bg": tp["btn_bg"], "hover": tp.get("btn_hover") or tp["bg"], "fg": tp["fg"], "sub": tp["sub"], "bd": tp["border"], "border_width": tp.get("border_width", 1.2)}
        b_gen = StyledActionBtn("⚡ 一键解析生成并安装上架", {**fb, **(tp.get("step4") if isinstance(tp.get("step4"), dict) else {})}, height=round(36*r))
        def _do_gen():
            nm = re.sub(r'[\\/:*?"<>|]', "_", ed_nm.text().strip()) or f"自定义配方_{int(time.time())}"
            try:
                out_txt = self._compile_pasted_recipe(nm, ed_cat.text().strip(), ed_dir.text().strip(), ed_raw.toPlainText())
                dst = os.path.join(RECIPE_DIR, f"{nm}.txt")
                if os.path.isfile(to_win_long_path(dst)) and not ask_yes_no_sync("覆盖配方确认", f"已存在【{nm}.txt】，是否覆盖？", dlg): return
                os.makedirs(to_win_long_path(RECIPE_DIR), exist_ok=True)
                with open(to_win_long_path(dst), "w", encoding="utf-8") as f: f.write(out_txt)
                self.reload_recipes(); self.app.beep("ok"); self.app.toast(f"✅ 已自动生成并上架配方：{nm}", "ok", 2600); dlg.accept()
            except Exception as ex: self.app.toast(f"❌ 生成失败：{ex}", "warn", 3000)
        b_gen.clicked.connect(_do_gen); vl.addWidget(b_gen); dlg.exec()

    def _show_help_dialog(self):
        r, tp = _ui_ratio(), _get_host_palette(self)
        dlg = QDialog(self); dlg.setWindowTitle("📖 工坊 · 配方使用与自制开发指南"); dlg.resize(round(620*r), round(480*r))
        dlg.setStyleSheet(f"QDialog{{background:{tp['bg']};color:{tp['fg']};}} QTextBrowser{{background:{tp['card']};color:{tp['fg']};border:1px solid {tp['border']};border-radius:6px;padding:12px;font-size:{round(13*r)}px;}}")
        vl = QVBoxLayout(dlg); vl.setContentsMargins(round(14*r), round(14*r), round(14*r), round(14*r)); vl.setSpacing(round(10*r))
        tb = QTextBrowser(dlg); enable_smooth_scroll(tb)
        tb.setHtml(f"""
        <h3 style='color:{tp['accent']};margin-top:0;'>🛠️ 一、工坊快速使用指南</h3>
        <p><b>1. 选择配方：</b>点击任意配方卡片进入详情页；鼠标悬停在卡片上可自动滚动查看完整说明。</p>
        <p><b>2. 回显与还原：</b>选中左侧资产后，右侧输入框会自动预填<b>游戏原版真实数值</b>。若某项想改回原版，只需<b>清空该输入框</b>（下拉框选“继承原版”）再点执行即可自动恢复！</p>
        <p><b>3. 批量写入：</b>支持按住 <code>Ctrl</code> / <code>Shift</code> 多选或点击左下角「全选可见项」，点击右下角按钮即可安全写入 <code>03_打包工作区</code>。</p>
        <p><b>4. 配方管理：</b>在卡片上<b>右键</b>可快速打开文本编辑、刷新列表或删除多余配方；将外部 <code>.txt</code> 配方直接拖入工坊大厅即可自动校验并热安装。</p>
        <h3 style='color:{tp['accent']};'>🧩 二、自制 / 扩展配方规范</h3>
        <p>• 所有配方均存放在 <code>插件\\工坊\\</code> 目录下，可随时参考内置的 <b>《标准配方开发示例模板》</b>。</p>
        <p>• 支持纯规则声明式写法（<code>[信息]</code> / <code>[扫描]</code> / <code>[名称映射]</code> / <code>[参数]</code> / <code>[规则]</code>）与高自由度 <code>[脚本]</code>（<code>preview(api)</code> + <code>run(api)</code>）。</p>
        """)
        vl.addWidget(tb, 1)
        fb = {"bg": tp["btn_bg"], "hover": tp.get("btn_hover") or tp["bg"], "fg": tp["fg"], "sub": tp["sub"], "bd": tp["border"], "border_width": tp.get("border_width", 1.2)}
        b_ok = StyledActionBtn("知道了", {**fb, **(tp.get("step2") if isinstance(tp.get("step2"), dict) else {})}, height=round(34*r), parent=dlg)
        b_ok.clicked.connect(dlg.accept); vl.addWidget(b_ok); dlg.exec()

    def _build_home(self):
        r = _ui_ratio(); root = QVBoxLayout(self.home_w); root.setContentsMargins(round(12*r), round(10*r), round(12*r), round(10*r)); root.setSpacing(round(10*r))
        tc = QFrame(); tc.setObjectName("Card"); top = QHBoxLayout(tc); top.setContentsMargins(round(14*r), round(10*r), round(14*r), round(10*r)); top.setSpacing(round(10*r))
        lbl = QLabel("🛠️ 工坊 · 配方库"); lbl.setStyleSheet(f"font-weight: bold; font-size: {round(15*r)}px;")
        self.ent_hub_search = QLineEdit(self.home_w); self.ent_hub_search.setPlaceholderText("🔍 输入关键词搜索配方卡片..."); self.ent_hub_search.textChanged.connect(self._filter_cards)
        tp = _get_host_palette(self)
        fb = {"bg": tp["btn_bg"], "hover": tp.get("btn_hover") or tp["bg"], "fg": tp["fg"], "sub": tp["sub"], "bd": tp["border"], "border_width": tp.get("border_width", 1.2)}
        self.btn_paste = StyledActionBtn("📋 创建配方", {**fb, **(tp.get("step4") if isinstance(tp.get("step4"), dict) else {})}, height=round(32*r)); self.btn_paste.setFixedWidth(round(108*r)); self.btn_paste.clicked.connect(self._show_paste_gen_dialog)
        self.btn_ref = StyledActionBtn("🔄 刷新配方列表", {**fb, **(tp.get("step1") if isinstance(tp.get("step1"), dict) else {})}, height=round(32*r)); self.btn_ref.setFixedWidth(round(142*r)); self.btn_ref.clicked.connect(self.reload_recipes)
        self.btn_help = StyledActionBtn("📖 帮助", {**fb, **(tp.get("step2") if isinstance(tp.get("step2"), dict) else {})}, height=round(32*r)); self.btn_help.setFixedWidth(round(92*r)); self.btn_help.clicked.connect(self._show_help_dialog)
        top.addWidget(lbl); top.addWidget(self.ent_hub_search, 1); top.addWidget(self.btn_paste); top.addWidget(self.btn_ref); top.addWidget(self.btn_help); root.addWidget(tc)
        sc = QScrollArea(); sc.setFrameShape(QFrame.NoFrame); sc.setWidgetResizable(True); enable_smooth_scroll(sc)
        self.grid_w = QWidget(); self.grid = QGridLayout(self.grid_w); self.grid.setContentsMargins(2, 4, 2, 6); self.grid.setSpacing(round(14*r)); self.grid.setAlignment(Qt.AlignTop)
        sc.setWidget(self.grid_w); root.addWidget(sc, 1)
    def _filter_cards(self, kw: str = ""):
        kw, r = kw.strip().lower(), _ui_ratio(); bw, sp = round(266 * r), round(12 * r); cols = max(2, (max(bw, self.width() - round(36 * r)) + sp) // max(200, bw))
        cw, ch = max(round(220 * r), (max(bw, self.width() - round(36 * r)) - sp * (cols - 1)) // cols), round(142 * r)
        while self.grid.count(): self.grid.takeAt(0)
        vis = 0
        for c, st in self.recipe_cards:
            if not kw or kw in st: c.setFixedSize(cw, ch); self.grid.addWidget(c, vis // cols, vis % cols); c.setVisible(True); vis += 1
            else: c.setVisible(False)
    def reload_recipes(self):
        self.recipe_cards.clear(); self._pre_cache.clear(); (self.work_page and self.work_page._recipe_cache.clear())
        while self.grid.count(): (it := self.grid.takeAt(0)).widget() and it.widget().deleteLater()
        os.makedirs(to_win_long_path(RECIPE_DIR), exist_ok=True); r, auto_recs = _ui_ratio(), []
        for fp in sorted(os.path.join(RECIPE_DIR, f) for f in os.listdir(to_win_long_path(RECIPE_DIR)) if f.lower().endswith(".txt")):
            rec = parse_recipe_txt(fp); info = rec["信息"]; nm, cat, desc = info.get("名称", os.path.basename(fp)), info.get("分类", "通用"), info.get("说明", "")
            c = _RecipeCard(rec, r, self.grid_w); c.clicked.connect(self._open_recipe); c.menu_req.connect(self._on_card_menu)
            self.recipe_cards.append((c, f"{nm} {cat} {desc} {os.path.basename(fp)}".lower()))
            if rec["扫描"].get("自动扫描", "").lower() in ("true", "1", "yes", "是"): auto_recs.append(rec)
        self.apply_theme()
        if auto_recs: threading.Thread(target=lambda: [self._bg_scan_one(rc) for rc in auto_recs if self._alive], daemon=True).start()
    def _bg_scan_one(self, rec: dict):
        hp = self.app.shared.get("home_page"); src_dir = hp.dirs.get("01_游戏原文件", "") if (hp and hasattr(hp, "dirs")) else os.path.join(clean_path(WORKSPACE_DIR), "01_游戏原文件")
        if not os.path.isdir(to_win_long_path(src_dir)): return
        sc = rec["扫描"]; cands = [os.path.join(src_dir, d) for d in (x.strip() for x in sc.get("目录", "").split(",") if x.strip()) if os.path.isdir(to_win_long_path(os.path.join(src_dir, d)))]
        roots = cands or [src_dir]
        in_p = tuple(x.strip().lower() for x in sc.get("包含前缀", "").split(",") if x.strip())
        feat, found = sc.get("包含特征", "").encode("utf-8"), []
        for fp_c in _collect_uasset_targets(src_dir, roots, in_p):
            try:
                lfp = to_win_long_path(fp_c)
                if os.path.getsize(lfp) <= 3 * 1024 * 1024 and (not feat or feat in open(lfp, "rb").read()): found.append((os.path.relpath(fp_c, src_dir), fp_c))
            except Exception: pass
        found.sort(key=lambda x: x[0].lower()); self._pre_cache[rec["file"]] = found
    def apply_theme(self):
        if not self._built or not self._alive: return
        tp, r = _get_host_palette(self), _ui_ratio()
        fb = {"bg": tp["btn_bg"], "hover": tp.get("btn_hover") or tp["bg"], "fg": tp["fg"], "sub": tp["sub"], "bd": tp["border"], "border_width": tp.get("border_width", 1.2)}
        for idx_b, (bt, sk, bw_px) in enumerate(((self.btn_paste, "step4", 108), (self.btn_ref, "step1", 142), (self.btn_help, "step2", 92))): bt._scale = r; bt._rgb_off = idx_b * 0.16; bt._bg_cache_key = None; bt.set_theme({**fb, **(tp.get(sk) if isinstance(tp.get(sk), dict) else {})}); bt._sync_fx_timer(); bt.update(); bt.setFixedWidth(round(bw_px * r)); lock_no_squeeze(bt)
        if self.work_page is not None: self.work_page.apply_theme()
        c_bg, s_bg, c_bd, ac = tp["card"], tp["bg"], tp["border"], tp["accent"]
        rad, bw = max(1, round(float(tp.get("card_radius", 8)) * r)), float(tp.get("border_width", 1.0) or 1.0)
        for c, _ in self.recipe_cards:
            c.setStyleSheet(f"QFrame#RecipeCard{{background:{c_bg};border:{bw:.1f}px solid {c_bd};border-radius:{rad}px;}} QFrame#RecipeCard:hover{{border:{max(1.6,bw):.1f}px solid {ac};}} QFrame#CardHdr,#CardBody{{background:{s_bg};border:1px solid {c_bd};border-radius:{max(1,round(4*r))}px;}}")
            for lb in c.findChildren(QLabel):
                o = lb.objectName(); lb.setStyleSheet(f"color:{tp['fg'] if o=='CardTitle' else (ac if o=='CatBadge' else tp['sub'])};font-weight:{'normal' if o=='CardDesc' else 'bold'};font-size:{round((13 if o=='CardTitle' else (11 if o=='CatBadge' else 12))*r)}px;background:transparent;")
        self._filter_cards(self.ent_hub_search.text())
        for w in [self, self.home_w, *self.home_w.findChildren(QWidget)]: w.style().unpolish(w); w.style().polish(w); w.update()

def setup(app):
    ui = WorkshopHub(app); app.shared["workshop_hub"] = ui; app.add_tab(ui, META["名称"], META["顺序"])
    app.on("theme_changed", lambda *_: ui.apply_theme())
    app.on_unload(lambda: (setattr(ui, "_alive", False), ui.work_page and setattr(ui.work_page, "_alive", False), app.shared.pop("workshop_hub", None), ui.deleteLater()))
