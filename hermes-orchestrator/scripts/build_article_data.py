# -*- coding: utf-8 -*-
"""
Script que converte os artigos em arquivos TypeScript para o cockpit-sin:
1. Documentos/ARTIGO_COMPLETO_FINAL.md -> cockpit-sin/src/data/articleData.ts (Versão Estendida)
2. Documentos/ARTIGO_LEITURA.md -> cockpit-sin/src/data/readingArticleData.ts (Versão de Leitura)

Gera:
- TOC com id, title, level
- HTML limpo preto e branco com IDs de ancoragem nos títulos
- Formatação especial de tabelas e equações
"""

import re
import json
from pathlib import Path
import markdown_it

def process_markdown_file(md_path: Path, out_ts_path: Path, article_var_name: str, toc_var_name: str, is_extended: bool = False):
    with open(md_path, "r", encoding="utf-8") as f:
        lines = f.readlines()
        
    clean_lines = []
    skip_next = 0
    toc = []
    used_ids = set()
    
    def generate_slug(text):
        s = text.lower()
        s = re.sub(r"[^\w\s-]", "", s)
        s = re.sub(r"[\s_]+", "-", s).strip("-")
        base = s[:45] if s else "secao"
        candidate = base
        idx = 1
        while candidate in used_ids:
            candidate = f"{base}-{idx}"
            idx += 1
        used_ids.add(candidate)
        return candidate

    first_h1_found = False

    for i, line in enumerate(lines):
        if skip_next > 0:
            skip_next -= 1
            continue
            
        # Pula repetições intermediárias do título principal do artigo estendido
        if is_extended and i > 5 and line.strip().startswith("# PREVISÃO PROBABILÍSTICA"):
            if i + 2 < len(lines) and lines[i+2].strip() == "---":
                skip_next = 2
                if i + 3 < len(lines) and lines[i+3].strip() == "":
                    skip_next = 3
                continue

        m = re.match(r"^(#{1,4})\s+(.+)$", line.strip())
        if m:
            level = len(m.group(1))
            raw_title = m.group(2).strip()
            clean_title = re.sub(r"\*+", "", raw_title).strip()
            
            if level == 1 and not first_h1_found:
                first_h1_found = True
                clean_lines.append(f"# <span id=\"topo-artigo\"></span>{raw_title}\n")
            else:
                # Se for o subtítulo logo abaixo do h1, não poluir o TOC
                if level == 2 and ("uma abordagem integrada" in clean_title.lower() or "subtítulo:" in clean_title.lower()):
                    clean_lines.append(f"## {raw_title}\n")
                    continue

                h_id = generate_slug(clean_title)
                # Inclui no sumário se for nível 2 ou 3, ou apêndices/anexos principais
                if level <= 3 or "apêndice" in clean_title.lower() or "anexo" in clean_title.lower():
                    toc.append({
                        "id": h_id,
                        "title": clean_title,
                        "level": level
                    })
                # Injeta a âncora no markdown
                clean_lines.append(f"{'#' * level} <span id=\"{h_id}\"></span>{raw_title}\n")
        else:
            clean_lines.append(line)

    full_md = "".join(clean_lines)

    # Converte com markdown_it habilitando tabelas
    md = markdown_it.MarkdownIt("commonmark", {"linkify": False, "html": True}).enable("table").enable("strikethrough")
    rendered_html = md.render(full_md)
    
    # Pós-processamento simples do HTML para estilização PB:
    # 1. Adiciona classes amigáveis nas tabelas
    rendered_html = rendered_html.replace("<table>", '<div class="table-wrapper"><table class="article-table">')
    rendered_html = rendered_html.replace("</table>", "</table></div>")
    
    # 2. Formata citações em bloco
    rendered_html = rendered_html.replace("<blockquote>", '<blockquote class="article-quote">')
    
    # 3. Formata links internos
    rendered_html = rendered_html.replace("<a ", '<a class="article-link" ')

    title_desc = "Artigo Científico Completo (Versão Estendida)" if is_extended else "Artigo de Leitura (Versão Inicial)"
    # Gera o arquivo TypeScript
    ts_content = f"""/**
 * Dados pré-compilados do {title_desc}
 * Fonte: {md_path.name}
 * Gerado automaticamente para a Landing Page PB com sumário lateral
 */

export interface ArticleTocItem {{
  id: string;
  title: string;
  level: number;
}}

export const {toc_var_name}: ArticleTocItem[] = {json.dumps(toc, indent=2, ensure_ascii=False)};

export const {article_var_name}: string = {json.dumps(rendered_html, ensure_ascii=False)};
"""

    out_ts_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_ts_path, "w", encoding="utf-8") as f:
        f.write(ts_content)
        
    print(f"Sucesso! Gerado {out_ts_path}")
    print(f"Total de itens no TOC: {len(toc)}")
    print(f"Tamanho do HTML: {len(rendered_html)} caracteres")

def build_all_articles():
    script_dir = Path(__file__).resolve().parent
    workspace_root = script_dir.parent.parent
    
    # 1. Artigo Completo (Estendida)
    extended_md = workspace_root / "Documentos" / "ARTIGO_COMPLETO_FINAL.md"
    extended_ts = workspace_root / "cockpit-sin" / "src" / "data" / "articleData.ts"
    print("Processando Versão Estendida...")
    process_markdown_file(extended_md, extended_ts, "ARTICLE_HTML", "ARTICLE_TOC", is_extended=True)

    # 2. Artigo de Leitura (Leitura)
    reading_md = workspace_root / "Documentos" / "ARTIGO_LEITURA.md"
    reading_ts = workspace_root / "cockpit-sin" / "src" / "data" / "readingArticleData.ts"
    print("\nProcessando Versão de Leitura...")
    process_markdown_file(reading_md, reading_ts, "READING_ARTICLE_HTML", "READING_ARTICLE_TOC", is_extended=False)

if __name__ == "__main__":
    build_all_articles()
