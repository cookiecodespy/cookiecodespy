"""Colour palettes shared by the hero and profile generators (stdlib only)."""

PALETTES = {
    # Proposal A — midnight + teal (calm, not neon)
    "midnight": {
        "dark": dict(bg="#060A12", win="#0A111E", panel="#0D1626", line="#1C2A40", muted="#71839C",
                     text="#D8E2EE", accent="#5EEAD4", chrome="#2DD4BF", dot="#F1F4F7", rain="#9AA7B6",
                     live="#FF5F57", ok="#34D399", shadow="#000000"),
        "light": dict(bg="#F5F7FA", win="#FFFFFF", panel="#F1F5F9", line="#D3DCE6", muted="#5A6A7F",
                      text="#0E1A2B", accent="#0F766E", chrome="#0D9488", dot="#0A0E13", rain="#5B6675",
                      live="#E5484D", ok="#059669", shadow="#94A3B8"),
    },
    # Proposal B — true black + mint, CRT feel
    "carbon": {
        "dark": dict(bg="#000000", win="#05080A", panel="#080C0F", line="#16211F", muted="#62736F",
                     text="#E3ECE9", accent="#7EE7C7", chrome="#34D3A6", dot="#FFFFFF", rain="#8D9A97",
                     live="#FF5F57", ok="#4ADE80", shadow="#000000"),
        "light": dict(bg="#FAFAF9", win="#FFFFFF", panel="#F4F6F5", line="#D6DEDB", muted="#55635F",
                      text="#0B1412", accent="#047857", chrome="#059669", dot="#000000", rain="#4B5552",
                      live="#E5484D", ok="#15803D", shadow="#A3B1AD"),
    },
    # V3 — black, white and Ferrari red (owner's choice, 2026-11-27)
    "ferrari": {
        "dark": dict(bg="#000000", win="#050505", panel="#0A0A0A", line="#262626", muted="#8C8C8C",
                     text="#F5F5F5", accent="#FF2800", chrome="#FF2800", dot="#FFFFFF", rain="#BDBDBD",
                     live="#FF2800", ok="#FF2800", shadow="#000000"),
        "light": dict(bg="#FFFFFF", win="#FFFFFF", panel="#F6F6F6", line="#DADADA", muted="#5C5C5C",
                      text="#0A0A0A", accent="#D40000", chrome="#D40000", dot="#000000", rain="#3D3D3D",
                      live="#D40000", ok="#D40000", shadow="#B5B5B5"),
    },
    # Proposal C — slate + steel cyan, HUD
    "slate": {
        "dark": dict(bg="#0B1017", win="#0F1620", panel="#121B27", line="#223042", muted="#7D8DA3",
                     text="#E2E8F0", accent="#67E8F9", chrome="#22B8CF", dot="#EEF2F6", rain="#94A3B8",
                     live="#FB7185", ok="#5EEAD4", shadow="#000000"),
        "light": dict(bg="#F4F6F9", win="#FFFFFF", panel="#EEF2F7", line="#CFD8E3", muted="#556378",
                      text="#0F172A", accent="#0E7490", chrome="#0891B2", dot="#0B1220", rain="#556070",
                      live="#E11D48", ok="#0F766E", shadow="#94A3B8"),
    },
}
