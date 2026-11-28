"""Qt style sheet for the WindowSetting row: button-style border, orange tint when detected."""

CSS: str = """
#WindowSetting {
    background-color: rgba(100, 100, 100, 100);
    border: 1px solid rgba(255, 255, 255, 200);
    border-radius: 6px;
}
#WindowSetting[detected="true"] {
    background-color: rgba(255, 127, 0, 140);
    border-color: rgb(255, 127, 0);
}
"""
