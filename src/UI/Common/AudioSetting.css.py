"""Qt style sheet for the AudioSetting row: button-style border, orange when its device is detected."""

CSS: str = """
#AudioSetting {
    background-color: rgba(100, 100, 100, 100);
    border: 1px solid rgba(255, 255, 255, 200);
    border-radius: 6px;
}
#AudioSetting[detected="true"] {
    background-color: rgba(255, 127, 0, 140);
    border-color: rgb(255, 127, 0);
}
"""
