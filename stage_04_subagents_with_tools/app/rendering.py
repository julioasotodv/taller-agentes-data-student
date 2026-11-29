from markdown_it import MarkdownIt


markdown = MarkdownIt("commonmark", {"html": False, "breaks": True}).enable("table")


def render_markdown(content: str) -> str:
    """Render Markdown while treating raw HTML as plain text."""
    return markdown.render(content)
