#!/usr/bin/env node
// Lista os imports de vários arquivos TypeScript/JavaScript de uma vez.
//
// Uso: node ts_imports.js <entrada.json>
//   entrada: {"files": [{"id": "<chave>", "text": "<código-fonte>"}, ...]}
//   saída (stdout), determinística (chaves ordenadas, especificadores na ordem do código,
//   sem repetição):
//     {"typescript_version": "5.9.3", "imports": {"<chave>": ["./a", "pkg", ...], ...}}
//
// Usa ts.preProcessFile (sem criar programa nem ler o disco): cobre `import`, `import type`,
// `export ... from`, `import x = require()`, `require()` e `import()` com texto literal.
// A resolução dos especificadores é feita em Python (revarq.domain.rules), não aqui.
//
// O TypeScript vem do `npx -p typescript@<versão>` do pipeline: o npx coloca o
// `node_modules/.bin` do pacote no PATH, e daí se acha o módulo `typescript`.

"use strict";

const fs = require("fs");
const path = require("path");

function loadTypeScript() {
  try {
    return require("typescript");
  } catch (ignored) {
    // segue para a busca pelo PATH do npx
  }
  for (const directory of (process.env.PATH || "").split(path.delimiter)) {
    if (path.basename(directory) !== ".bin") continue;
    try {
      return require(path.join(path.dirname(directory), "typescript"));
    } catch (ignored) {
      // tenta o próximo
    }
  }
  return null;
}

function importsOf(ts, text) {
  const info = ts.preProcessFile(text, /* readImportFiles */ true, /* detectJavaScriptImports */ true);
  const seen = new Set();
  for (const imported of info.importedFiles) seen.add(imported.fileName);
  return Array.from(seen);
}

function main(argv) {
  if (argv.length !== 1) {
    process.stderr.write("usage: ts_imports.js <input.json>\n");
    return 2;
  }
  const ts = loadTypeScript();
  if (ts === null || typeof ts.preProcessFile !== "function") {
    process.stderr.write("typescript with preProcessFile is not available\n");
    return 3;
  }
  const input = JSON.parse(fs.readFileSync(argv[0], "utf8"));
  const imports = {};
  for (const file of [...input.files].sort((a, b) => (a.id < b.id ? -1 : a.id > b.id ? 1 : 0))) {
    imports[file.id] = importsOf(ts, file.text);
  }
  process.stdout.write(JSON.stringify({ typescript_version: ts.version, imports }) + "\n");
  return 0;
}

process.exitCode = main(process.argv.slice(2));
