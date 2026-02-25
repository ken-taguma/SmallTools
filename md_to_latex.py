"""
Markdown to LaTeX Converter (日本語 / LuaLaTeX 対応)
======================================================
MarkdownテキストをLaTeX形式に変換するスクリプト。
出力ファイルは lualatex でコンパイルすることを前提としています。

使い方:
    python md_to_latex.py input.md -o output.tex
    python md_to_latex.py input.md          # 標準出力に表示

コンパイル例:
    lualatex output.tex
"""

import re
import sys
import argparse
from pathlib import Path


# ─────────────────────────────────────────
# 変換ルール
# ─────────────────────────────────────────

def escape_latex_special(text: str) -> str:
    """LaTeXの特殊文字をエスケープする（数式・コマンド部分を除く）"""
    # バックスラッシュは最初に置換する
    text = text.replace("\\", r"\textbackslash{}")
    specials = {
        "&":  r"\&",
        "%":  r"\%",
        "$":  r"\$",
        "#":  r"\#",
        "_":  r"\_",
        "{":  r"\{",
        "}":  r"\}",
        "~":  r"\textasciitilde{}",
        "^":  r"\textasciicircum{}",
    }
    for ch, rep in specials.items():
        text = text.replace(ch, rep)
    return text


def convert_inline(text: str) -> str:
    """インライン要素（太字・斜体・コード・リンク・画像）を変換する"""

    # インラインコード（エスケープより先に処理）
    text = re.sub(r"`(.+?)`", lambda m: r"\texttt{" + m.group(1) + r"}", text)

    # 特殊文字エスケープ（コードブロック内部は除く）
    text = escape_latex_special(text)

    # 太字 + 斜体
    text = re.sub(r"\*\*\*(.+?)\*\*\*", r"\\textbf{\\textit{\1}}", text)
    text = re.sub(r"___(.+?)___",       r"\\textbf{\\textit{\1}}", text)

    # 太字
    text = re.sub(r"\*\*(.+?)\*\*", r"\\textbf{\1}", text)
    text = re.sub(r"__(.+?)__",     r"\\textbf{\1}", text)

    # 斜体
    text = re.sub(r"\*(.+?)\*", r"\\textit{\1}", text)
    text = re.sub(r"_(.+?)_",   r"\\textit{\1}", text)

    # 取り消し線
    text = re.sub(r"~~(.+?)~~", r"\\sout{\1}", text)

    # 画像 ![alt](url)
    text = re.sub(
        r"!\[([^\]]*)\]\(([^)]+)\)",
        lambda m: r"\includegraphics{" + m.group(2) + r"}",
        text,
    )

    # リンク [text](url)
    text = re.sub(
        r"\[([^\]]+)\]\(([^)]+)\)",
        lambda m: r"\href{" + m.group(2) + r"}{" + m.group(1) + r"}",
        text,
    )

    return text


def convert_table(lines: list[str]) -> str:
    """Markdownテーブルを tabular 環境に変換する"""
    rows = []
    for line in lines:
        # 区切り行（---|---）はスキップ
        if re.match(r"^\|?[\s\-|:]+\|?$", line):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        rows.append(cells)

    if not rows:
        return ""

    col_count = max(len(r) for r in rows)
    col_spec = "l" * col_count

    result = [f"\\begin{{tabular}}{{{'|'.join(['l'] * col_count)}}}"]
    result.append("\\hline")
    for i, row in enumerate(rows):
        # セルのインライン変換
        cells = [convert_inline(c) for c in row]
        # 列数を揃える
        while len(cells) < col_count:
            cells.append("")
        result.append(" & ".join(cells) + r" \\")
        result.append("\\hline")
    result.append("\\end{tabular}")
    return "\n".join(result)


def convert_body(md: str) -> str:
    """Markdownの本文をLaTeXのbody部分に変換する"""
    lines = md.splitlines()
    output = []

    i = 0
    in_code_block = False
    code_lang = ""
    code_lines = []

    in_list = []        # スタック: "ul" or "ol"
    in_blockquote = False
    table_lines = []
    in_table = False

    def flush_list():
        """リストのクローズタグをすべて出力"""
        while in_list:
            env = in_list.pop()
            output.append(f"\\end{{{env}}}")

    def flush_table():
        if table_lines:
            output.append(convert_table(table_lines))
            table_lines.clear()

    while i < len(lines):
        line = lines[i]

        # ──── コードブロック ────
        fence = re.match(r"^```(\w*)", line)
        if fence:
            if not in_code_block:
                flush_list()
                in_code_block = True
                code_lang = fence.group(1)
                code_lines = []
            else:
                in_code_block = False
                code_body = "\n".join(code_lines)
                output.append(r"\begin{verbatim}")
                output.append(code_body)
                output.append(r"\end{verbatim}")
            i += 1
            continue

        if in_code_block:
            code_lines.append(line)
            i += 1
            continue

        # ──── テーブル ────
        if "|" in line:
            in_table = True
            table_lines.append(line)
            i += 1
            continue
        elif in_table:
            flush_table()
            in_table = False

        # ──── 水平線 ────
        if re.match(r"^(-{3,}|\*{3,}|_{3,})$", line.strip()):
            flush_list()
            output.append(r"\hrulefill")
            i += 1
            continue

        # ──── 見出し ────
        heading = re.match(r"^(#{1,6})\s+(.*)", line)
        if heading:
            flush_list()
            level = len(heading.group(1))
            title = convert_inline(heading.group(2))
            cmds = {
                1: "section",
                2: "subsection",
                3: "subsubsection",
                4: "paragraph",
                5: "subparagraph",
                6: "subparagraph",  # LaTeXは6段階なし
            }
            output.append(f"\\{cmds[level]}{{{title}}}")
            i += 1
            continue

        # ──── 引用 ────
        bq = re.match(r"^>\s?(.*)", line)
        if bq:
            if not in_blockquote:
                flush_list()
                output.append(r"\begin{quote}")
                in_blockquote = True
            output.append(convert_inline(bq.group(1)))
            i += 1
            continue
        elif in_blockquote:
            output.append(r"\end{quote}")
            in_blockquote = False

        # ──── 順序なしリスト ────
        ul = re.match(r"^(\s*)([-*+])\s+(.*)", line)
        if ul:
            indent = len(ul.group(1)) // 2
            # ネストの調整
            while len(in_list) > indent + 1:
                output.append(f"\\end{{{in_list.pop()}}}")
            if len(in_list) == indent:
                output.append(r"\begin{itemize}")
                in_list.append("itemize")
            output.append(r"\item " + convert_inline(ul.group(3)))
            i += 1
            continue

        # ──── 順序付きリスト ────
        ol = re.match(r"^(\s*)\d+\.\s+(.*)", line)
        if ol:
            indent = len(ol.group(1)) // 2
            while len(in_list) > indent + 1:
                output.append(f"\\end{{{in_list.pop()}}}")
            if len(in_list) == indent:
                output.append(r"\begin{enumerate}")
                in_list.append("enumerate")
            output.append(r"\item " + convert_inline(ol.group(2)))
            i += 1
            continue

        # ──── 空行 ────
        if line.strip() == "":
            flush_list()
            output.append("")  # 段落区切り
            i += 1
            continue

        # ──── 通常の段落 ────
        flush_list()
        output.append(convert_inline(line))
        i += 1

    # 閉じ忘れ処理
    flush_list()
    if in_blockquote:
        output.append(r"\end{quote}")
    if in_table:
        flush_table()

    return "\n".join(output)


# ─────────────────────────────────────────
# LaTeXドキュメント全体の生成
# ─────────────────────────────────────────

LATEX_PREAMBLE = r"""\documentclass[12pt,a4paper,lualatex,ja=standard]{bxjsarticle}
\usepackage{luatexja}               % 日本語組版
\usepackage{luatexja-fontspec}      % 日本語フォント設定
\usepackage{hyperref}
\usepackage{graphicx}
\usepackage{ulem}                   % \sout (取り消し線)
\usepackage{booktabs}
\usepackage{geometry}
\geometry{margin=2.5cm}

\begin{document}
"""

LATEX_SUFFIX = r"""
\end{document}
"""


def md_to_latex(md_text: str, standalone: bool = True) -> str:
    body = convert_body(md_text)
    if standalone:
        return LATEX_PREAMBLE + body + LATEX_SUFFIX
    return body


# ─────────────────────────────────────────
# CLI
# ─────────────────────────────────────────

def main():
    parser = argparse.ArgumentParser(description="Markdown → LaTeX 変換ツール")
    parser.add_argument("input", help="入力Markdownファイル")
    parser.add_argument("-o", "--output", help="出力LaTeXファイル（省略時は標準出力）")
    parser.add_argument(
        "--body-only",
        action="store_true",
        help="プリアンブルなしの本文のみ出力",
    )
    args = parser.parse_args()

    md_text = Path(args.input).read_text(encoding="utf-8")
    latex = md_to_latex(md_text, standalone=not args.body_only)

    if args.output:
        Path(args.output).write_text(latex, encoding="utf-8")
        print(f"✅  変換完了: {args.output}")
    else:
        print(latex)


if __name__ == "__main__":
    main()