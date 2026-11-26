const fs = require('fs');
const path = require('path');
const katex = require('katex');

function renderMathInFile(fileName, marker) {
  const dataFile = path.join(__dirname, '../src/data', fileName);
  if (!fs.existsSync(dataFile)) {
    console.log(`File not found: ${dataFile}`);
    return;
  }
  let raw = fs.readFileSync(dataFile, 'utf-8');

  const idx = raw.indexOf(marker);
  if (idx === -1) {
    console.error(`Marker "${marker}" not found in ${fileName}`);
    return;
  }

  const prefix = raw.slice(0, idx + marker.length);
  let jsonStr = raw.slice(idx + marker.length).trim();
  if (jsonStr.endsWith(';')) jsonStr = jsonStr.slice(0, -1);

  let html = JSON.parse(jsonStr);
  console.log(`[${fileName}] Original HTML length:`, html.length);

  // 1. Double dollar display math: $$...$$
  html = html.replace(/\$\$([\s\S]*?)\$\$/g, (match, formula) => {
    try {
      const cleanFormula = formula.replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&amp;/g, '&').trim();
      return katex.renderToString(cleanFormula, { displayMode: true, throwOnError: false });
    } catch (err) {
      return match;
    }
  });

  // 2. Single dollar inline math: $...$
  html = html.replace(/\$([^\$\n\r]+?)\$/g, (match, formula) => {
    try {
      if (/^\s|\s$/.test(formula)) return match;
      const cleanFormula = formula.replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&amp;/g, '&').trim();
      return katex.renderToString(cleanFormula, { displayMode: false, throwOnError: false });
    } catch (err) {
      return match;
    }
  });

  console.log(`[${fileName}] HTML with KaTeX rendered length:`, html.length);

  const updated = prefix + JSON.stringify(html) + ';\n';
  fs.writeFileSync(dataFile, updated, 'utf-8');
  console.log(`Successfully updated ${fileName} with pre-rendered KaTeX math!`);
}

renderMathInFile('articleData.ts', 'export const ARTICLE_HTML: string = ');
renderMathInFile('readingArticleData.ts', 'export const READING_ARTICLE_HTML: string = ');
