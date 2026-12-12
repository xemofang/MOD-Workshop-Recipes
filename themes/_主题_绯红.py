# -*- coding: utf-8 -*-
META = {"名称": "主题·绯红", "版本": "2.4", "顺序": 97}

import math
from PySide6.QtCore import Qt, QPointF
from PySide6.QtGui import QColor, QPen, QLinearGradient, QPainterPath
from _动效引擎 import ensure_custom_tile, register_fx

def _paint_tac_tile(pt, sz, c_cross, c_dot):
    pt.setPen(QPen(QColor(*c_cross), 1.2))
    pt.drawLine(1, 5, 9, 5); pt.drawLine(5, 1, 5, 9)
    pt.setPen(Qt.NoPen); pt.setBrush(QColor(*c_dot))
    pt.drawEllipse(QPointF(sz * 0.5 + 2.5, sz * 0.5 + 2.5), 1.4, 1.4)

_R_DK = ensure_custom_tile("tac_cross_dk_v2", 32, lambda pt, sz: _paint_tac_tile(pt, sz, (251, 113, 133, 55), (244, 63, 94, 26)))
_R_LT = ensure_custom_tile("tac_cross_lt_v2", 32, lambda pt, sz: _paint_tac_tile(pt, sz, (244, 63, 94, 46), (225, 29, 72, 22)))

def _draw_tac_radar_fx(out, w, h, rad, y_off, scale, act, anim_t, t, dashed=False, pressed=False):
    clip = QPainterPath(); clip.addRoundedRect(1.5, 1.5 + y_off, max(1.0, w - 3.0), max(1.0, h - 3.0 - y_off), rad, rad)
    out.setClipPath(clip)
    spd = (1.25 if act else 0.65) * float(t.get("pulse_speed", 1.0) or 1.0)
    ac = QColor(t["bd"])
    scan_x = (w * 0.5) + (w * 0.48) * math.sin(anim_t * spd * 1.8)
    beam = QLinearGradient(scan_x - 24, 0, scan_x + 24, 0)
    b0, b1 = QColor(ac), QColor(ac.lighter(135)); b0.setAlpha(0); b1.setAlpha(95 if act else 50)
    beam.setColorAt(0.0, b0); beam.setColorAt(0.5, b1); beam.setColorAt(1.0, b0)
    out.setPen(Qt.NoPen); out.setBrush(beam); out.drawRect(round(scan_x - 24), round(1 + y_off), 48, round(h - 2 - y_off))
    ln_c = QColor(ac.lighter(145)); ln_c.setAlpha(200 if act else 110)
    out.setPen(QPen(ln_c, 1.4)); out.drawLine(QPointF(scan_x, 2 + y_off), QPointF(scan_x, h - 2))
    out.setClipping(False)
    tk = max(4.0, 5.0 * scale); out.setPen(QPen(ac, 1.8 if act else 1.3))
    for cx, cy, dx, dy in ((2, 2 + y_off, 1, 1), (w - 2, 2 + y_off, -1, 1), (2, h - 2, 1, -1), (w - 2, h - 2, -1, -1)):
        out.drawLine(QPointF(cx, cy), QPointF(cx + dx * tk, cy)); out.drawLine(QPointF(cx, cy), QPointF(cx, cy + dy * tk))
    pulse = 0.5 + 0.5 * math.sin(anim_t * spd * 4.5)
    dc = QColor(ac.lighter(150)); dc.setAlpha(round(120 + 135 * pulse))
    out.setPen(Qt.NoPen); out.setBrush(dc); out.drawEllipse(QPointF(w - 9 * scale, 8 * scale + y_off), 2.2 * scale, 2.2 * scale)

register_fx("tac_radar_fx", _draw_tac_radar_fx)

TAC_DARK = {
    "dark": True, "bg": "#0B080A", "card": "#151014", "fg": "#F8FAFC", "sub": "#9CA3AF",
    "border": "#3B1822", "accent": "#F43F5E", "btn_bg": "#1E151B", "btn_hover": "#2E1E28", "btn_pressed": "#120B0F",
    "card_radius": 2, "btn_radius": 1, "border_width": 1.6, "tab_pos": "top", "tab_align": "center", "tab_style": "default", "tab_radius": 1, "tab_gap": "normal", "tab_fx": "radar_ping", "switch_shape": "square", "fx": {"pulse_speed": 1.4, "btn_gloss": False, "tac_radar_fx": True}, "btn_grad": ["#BE123C", "#F43F5E"],
    "zone_in":  {"bg": "#241017", "hover": "#381622", "fg": "#FDA4AF", "sub": "#F43F5E", "bd": "#E11D48"},
    "zone_out": {"bg": "#0D1F22", "hover": "#132E33", "fg": "#67E8F9", "sub": "#06B6D4", "bd": "#0891B2"},
    "zone_mid": {"bg": "#1A1624", "hover": "#262036", "fg": "#C4B5FD", "sub": "#8B5CF6", "bd": "#7C3AED"},
    "zone_warn":{"bg": "#33160A", "hover": "#4D200E", "fg": "#FDBA74", "sub": "#F97316", "bd": "#EA580C"},
    "step1":      {"bg": "#261018", "hover": "#3B1724", "fg": "#FECDD3", "sub": "#F43F5E", "bd": "#E11D48"},
    "step1_warn": {"bg": "#33160A", "hover": "#4D200E", "fg": "#FDBA74", "sub": "#F97316", "bd": "#EA580C"},
    "step2":      {"bg": "#111C2E", "hover": "#192A45", "fg": "#93C5FD", "sub": "#3B82F6", "bd": "#2563EB"},
    "step2_warn": {"bg": "#C2410C", "hover": "#EA580C", "fg": "#FFFFFF", "sub": "#FFEDD5", "bd": "#FB923C"},
    "step3":      {"bg": "#0D2326", "hover": "#133438", "fg": "#67E8F9", "sub": "#06B6D4", "bd": "#0891B2"},
    "step3_warn": {"bg": "#C2410C", "hover": "#EA580C", "fg": "#FFFFFF", "sub": "#FFEDD5", "bd": "#FB923C"},
    "step4":      {"bg": "#E11D48", "hover": "#F43F5E", "fg": "#FFFFFF", "sub": "#FFE4E6", "bd": "#FDA4AF"},
    "step4_warn": {"bg": "#D97706", "hover": "#F59E0B", "fg": "#09090B", "sub": "#FEF3C7", "bd": "#FDE047"},
    "extra_qss": f"""
        QFrame#Card, QGroupBox {{ border: 1px solid #4C1D2B; border-top: 2px solid #F43F5E; background-color: #151014; background-image: url("{_R_DK}"); }}
        QGroupBox::title {{ color: #FB7185; border-left: 3px solid #F43F5E; padding-left: 6px; font-weight: bold; }}
        QHeaderView::section {{ border-bottom: 1.5px solid #F43F5E; background-color: #0B080A; color: #FDA4AF; }}
    """
}

TAC_LIGHT = {
    **TAC_DARK, "dark": False, "bg": "#F1F5F9", "card": "#FFFFFF", "fg": "#0F172A", "sub": "#475569",
    "border": "#CBD5E1", "accent": "#E11D48", "btn_bg": "#F8FAFC", "btn_hover": "#E2E8F0", "btn_pressed": "#CBD5E1",
    "btn_grad": ["#BE123C", "#E11D48"],
    "zone_in":  {"bg": "#FFF1F2", "hover": "#FFE4E6", "fg": "#9F1239", "sub": "#E11D48", "bd": "#F43F5E"},
    "step1":    {"bg": "#FFF1F2", "hover": "#FFE4E6", "fg": "#9F1239", "sub": "#E11D48", "bd": "#FB7185"},
    "step2":    {"bg": "#EFF6FF", "hover": "#DBEAFE", "fg": "#1E40AF", "sub": "#2563EB", "bd": "#3B82F6"},
    "step3":    {"bg": "#ECFEFF", "hover": "#CFFAFE", "fg": "#155E75", "sub": "#0891B2", "bd": "#06B6D4"},
    "step4":    {"bg": "#E11D48", "hover": "#BE123C", "fg": "#FFFFFF", "sub": "#FFE4E6", "bd": "#9F1239"},
    "extra_qss": f"""
        QFrame#Card, QGroupBox {{ border: 1px solid #CBD5E1; border-top: 2px solid #E11D48; background-color: #FFFFFF; background-image: url("{_R_LT}"); }}
        QGroupBox::title {{ color: #9F1239; border-left: 3px solid #E11D48; padding-left: 6px; font-weight: bold; }}
        QHeaderView::section {{ border-bottom: 1.5px solid #E11D48; color: #9F1239 !important; }}
    """
}

THEME_PACKS = {"绯红战术·暗夜特工": (True, TAC_DARK), "绯红战术·白银行动": (False, TAC_LIGHT)}
