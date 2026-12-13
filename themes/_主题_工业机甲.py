# -*- coding: utf-8 -*-

META = {"名称": "主题·工业机甲", "版本": "3.0", "顺序": 92}

MECHA_DARK = {
    # --- [静态配色与形状区] ---
    "dark": True,
    "bg": "#0B0E14",
    "card": "#131722",
    "fg": "#E2E8F0",
    "sub": "#8B9BB4",
    "border": "#2A3447",
    "accent": "#F59E0B",
    "btn_bg": "#1B2230",
    "btn_hover": "#263042",
    "btn_pressed": "#0F131C",
    "card_radius": 2,
    "btn_radius": 1,
    "border_width": 1.6,
    "switch_shape": "square",
    # --- [动效引擎参数区] ---
    "fx": { "pulse_speed": 1.45, "btn_gloss": False, },
    "btn_grad": ["#D97706", "#F59E0B"],
    "zone_in":  {"bg": "#1A160D", "hover": "#2B2210", "fg": "#FCD34D", "sub": "#F59E0B", "bd": "#D97706"},
    "zone_out": {"bg": "#0D1F1D", "hover": "#132E2B", "fg": "#5EEAD4", "sub": "#14B8A6", "bd": "#0D9488"},
    "zone_mid": {"bg": "#0D1F1D", "hover": "#132E2B", "fg": "#5EEAD4", "sub": "#14B8A6", "bd": "#0D9488"},
    "zone_warn":{"bg": "#2B1114", "hover": "#3F171C", "fg": "#FDA4AF", "sub": "#F43F5E", "bd": "#E11D48"},
    "step1":      {"bg": "#1C1912", "hover": "#2E2718", "fg": "#FDE68A", "sub": "#F59E0B", "bd": "#D97706"},
    "step1_warn": {"bg": "#2B1114", "hover": "#42161B", "fg": "#FECDD3", "sub": "#FB7185", "bd": "#E11D48"},
    "step2":      {"bg": "#111D2E", "hover": "#192B45", "fg": "#7DD3FC", "sub": "#38BDF8", "bd": "#0284C7"},
    "step2_warn": {"bg": "#9F1239", "hover": "#BE123C", "fg": "#FFFFFF", "sub": "#FFE4E6", "bd": "#FB7185"},
    "step3":      {"bg": "#0E2220", "hover": "#153330", "fg": "#5EEAD4", "sub": "#2DD4BF", "bd": "#0D9488"},
    "step3_warn": {"bg": "#9F1239", "hover": "#BE123C", "fg": "#FFFFFF", "sub": "#FFE4E6", "bd": "#FB7185"},
    "step4":      {"bg": "#D97706", "hover": "#F59E0B", "fg": "#0B0E14", "sub": "#FEF3C7", "bd": "#FBBF24"},
    "step4_warn": {"bg": "#E11D48", "hover": "#F43F5E", "fg": "#FFFFFF", "sub": "#FFE4E6", "bd": "#FDA4AF"},
    "extra_qss": """
        QGroupBox { border-top: 2px solid #F59E0B; border-left: 1px solid #2A3447; border-right: 1px solid #2A3447; border-bottom: 1px solid #2A3447; }
        QGroupBox::title { color: #F59E0B; letter-spacing: 1px; }
        QTabBar::tab { border-top: 2px solid transparent; letter-spacing: 0.5px; }
        QTabBar::tab:selected { border-top: 2px solid #F59E0B; color: #FCD34D; background-color: #131722; }
        QTableWidget, QPlainTextEdit { font-family: "Consolas", "Microsoft YaHei UI"; }
        QHeaderView::section { border-bottom: 1.5px solid #F59E0B; color: #FBBF24; }
    """
}

MECHA_LIGHT = {
    # --- [静态配色与形状区] ---
    "dark": False,
    "bg": "#E5E9F0",
    "card": "#F8FAFC",
    "fg": "#0F172A",
    "sub": "#475569",
    "border": "#94A3B8",
    "accent": "#EA580C",
    "btn_bg": "#EEF2F6",
    "btn_hover": "#E2E8F0",
    "btn_pressed": "#CBD5E1",
    "card_radius": 2,
    "btn_radius": 1,
    "border_width": 1.5,
    "switch_shape": "square",
    # --- [动效引擎参数区] ---
    "fx": { "pulse_speed": 1.35, "btn_gloss": False, },
    "btn_grad": ["#EA580C", "#F97316"],
    "zone_in":  {"bg": "#FFF7ED", "hover": "#FFEDD5", "fg": "#9A3412", "sub": "#EA580C", "bd": "#F97316"},
    "zone_out": {"bg": "#F0FDFA", "hover": "#CCFBF1", "fg": "#115E59", "sub": "#0D9488", "bd": "#14B8A6"},
    "zone_mid": {"bg": "#F0FDFA", "hover": "#CCFBF1", "fg": "#115E59", "sub": "#0D9488", "bd": "#14B8A6"},
    "zone_warn":{"bg": "#FFF1F2", "hover": "#FFE4E6", "fg": "#9F1239", "sub": "#E11D48", "bd": "#F43F5E"},
    "step1":      {"bg": "#FFF7ED", "hover": "#FFEDD5", "fg": "#9A3412", "sub": "#EA580C", "bd": "#FB923C"},
    "step1_warn": {"bg": "#FFF1F2", "hover": "#FFE4E6", "fg": "#9F1239", "sub": "#E11D48", "bd": "#FB7185"},
    "step2":      {"bg": "#F0F9FF", "hover": "#E0F2FE", "fg": "#075985", "sub": "#0284C7", "bd": "#38BDF8"},
    "step2_warn": {"bg": "#E11D48", "hover": "#BE123C", "fg": "#FFFFFF", "sub": "#FFE4E6", "bd": "#9F1239"},
    "step3":      {"bg": "#F0FDFA", "hover": "#CCFBF1", "fg": "#115E59", "sub": "#0D9488", "bd": "#2DD4BF"},
    "step3_warn": {"bg": "#E11D48", "hover": "#BE123C", "fg": "#FFFFFF", "sub": "#FFE4E6", "bd": "#9F1239"},
    "step4":      {"bg": "#EA580C", "hover": "#C2410C", "fg": "#FFFFFF", "sub": "#FFEDD5", "bd": "#9A3412"},
    "step4_warn": {"bg": "#E11D48", "hover": "#BE123C", "fg": "#FFFFFF", "sub": "#FFE4E6", "bd": "#9F1239"},
    "extra_qss": """
        QGroupBox { border-top: 2px solid #EA580C; }
        QGroupBox::title { color: #C2410C; letter-spacing: 1px; }
        QTabBar::tab { border-top: 2px solid transparent; }
        QTabBar::tab:selected { border-top: 2px solid #EA580C; color: #C2410C; background-color: #F8FAFC; }
        QTableWidget, QPlainTextEdit { font-family: "Consolas", "Microsoft YaHei UI"; }
        QHeaderView::section { border-bottom: 1.5px solid #EA580C; color: #9A3412; }
    """
}

THEME_PACKS = {
    "工业机甲·暗黑": (True, MECHA_DARK),
    "工业机甲·白钛": (False, MECHA_LIGHT),
}
