() => {
  const RE = /R\$\s*[\d.]+(,\d{2})?/;
  const vis = e => { const r = e.getBoundingClientRect(); const s = getComputedStyle(e);
    return r.width > 0 && r.height > 0 && s.visibility !== "hidden" && s.display !== "none"; };
  const riscado = e => { for (let x = e; x && x !== document.body; x = x.parentElement) {
    if (/^(DEL|S|STRIKE)$/.test(x.tagName) || getComputedStyle(x).textDecorationLine.includes("line-through")) return true; } return false; };
  const ehTitulo = e => /^H[1-6]$/.test(e.tagName) || /(title|titulo|nome|name|heading)/i.test(e.className || "");
  // menores elementos que contêm um preço
  const todos = [...document.querySelectorAll("body *")].filter(e => !/^(SCRIPT|STYLE|NOSCRIPT|OPTION)$/.test(e.tagName) && RE.test(e.innerText || ""));
  const folhas = todos.filter(e => ![...e.children].some(c => RE.test(c.innerText || "")) && vis(e) && !riscado(e));
  const out = [];
  for (const f of folhas) {
    const txt = f.innerText;
    if (/(economize|economia|parcela|juros|\d+\s*x\s|desconto de|frete|total|subtotal)/i.test(txt)) continue;
    const todosValores = txt.match(new RegExp(RE.source, "g")) || [];
    const valor = todosValores[todosValores.length - 1];   // "de R$ 95 → R$ 90" fica com o último
    if (!valor || /R\$\s*0(,00)?$/.test(valor.trim())) continue;
    let rotulo = "";
    // contexto (ex.: "Inteira:", "Meia:") = linha anterior mais próxima dentro do bloco
    let contexto = "";
    const CTX = /^(inteira|meia|adulto|crian|infantil|idoso|s[eê]nior|estudante|morador|kids|melhor idade|pcd|professor)/i;
    for (let a = f.parentElement, n = 0; a && n < 3 && !contexto; a = a.parentElement, n++) {
      const linhas = a.innerText.split("\n").map(s => s.trim()).filter(Boolean);
      const i = linhas.findIndex(l => l.includes(valor.replace(/\s+/g, " ").trim()) || l.replace(/\s+/g, " ").includes(valor.replace(/\s+/g, " ").trim()));
      for (let j = i; j >= 0 && j >= i - 4; j--) {
        if (CTX.test(linhas[j]) && !/economize/i.test(linhas[j])) { contexto = linhas[j].replace(/R\$.*/, "").replace(/:\s*$/, "").trim(); break; }
      }
    }
    for (let a = f.parentElement, n = 0; a && a !== document.body && n < 10; a = a.parentElement, n++) {
      const precosNoBloco = (a.innerText.match(new RegExp(RE.source, "g")) || []).length;
      if (precosNoBloco > 6) break;
      const t = [...a.querySelectorAll("*")].find(x => ehTitulo(x) && vis(x) && x.innerText.trim() && !RE.test(x.innerText) && x.innerText.trim().length < 90);
      if (t) { rotulo = t.innerText.trim().replace(/\s+/g, " "); break; }
    }
    out.push({ rotulo, contexto, valor });
  }
  return out;
}
