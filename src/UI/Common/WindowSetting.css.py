"""Qt style sheet for the WindowSetting row: button-style border, red when recorded, yellow when matched."""

CSS: str = """
#WindowSetting {
    background-color: rgba(100, 100, 100, 100);
    border: 1px solid rgba(255, 255, 255, 200);
    border-radius: 6px;
}
#WindowSetting[state="recording"] {
    background-color: rgba(255, 0, 0, 140);
    border-color: rgb(255, 0, 0);
}
#WindowSetting[state="matched"] {
    background-color: rgba(255, 220, 0, 120);
    border-color: rgb(255, 220, 0);
}
"""
