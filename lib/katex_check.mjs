#!/usr/bin/env node
/**
 * Full-corpus KaTeX math-span validator for autocrank-spools.
 * Reads JSON { macros: {...}, spans: [{ loc, display, tex }, ...] } from file arg or stdin
 * and writes JSON summary to stdout.
 */
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { createRequire } from "node:module";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const require = createRequire(import.meta.url);

const katexPath =
  process.env.AUTOCRANK_KATEX_JS ||
  path.join(__dirname, "vendor", "katex.min.js");
const katex = require(katexPath);

const inputArg = process.argv[2];
const raw = inputArg
  ? fs.readFileSync(inputArg, "utf8")
  : fs.readFileSync(0, "utf8");
const payload = JSON.parse(raw);

const baseMacros = payload.macros || {};
const spans = payload.spans || [];
const maxExamples = Number(payload.max_examples ?? 30);

let passed = 0;
let errorCount = 0;
let warningCount = 0;
const errors = [];
const warnings = [];

for (const sp of spans) {
  const spanWarnings = [];
  const macrosCopy = { ...baseMacros };
  try {
    katex.renderToString(sp.tex, {
      displayMode: Boolean(sp.display),
      throwOnError: true,
      macros: macrosCopy,
      strict: (errorCode, errorMsg) => {
        spanWarnings.push({ errorCode, errorMsg });
        return "ignore";
      },
    });
    passed += 1;
    if (spanWarnings.length > 0) {
      warningCount += 1;
      if (warnings.length < maxExamples) {
        warnings.push({
          loc: sp.loc,
          display: Boolean(sp.display),
          tex: sp.tex.slice(0, 240),
          warnings: spanWarnings.slice(0, 5),
        });
      }
    }
  } catch (err) {
    errorCount += 1;
    if (errors.length < maxExamples) {
      errors.push({
        loc: sp.loc,
        display: Boolean(sp.display),
        tex: sp.tex.slice(0, 240),
        error: String(err && err.message ? err.message : err),
      });
    }
  }
}

process.stdout.write(
  JSON.stringify(
    {
      total: spans.length,
      passed,
      error_count: errorCount,
      warning_count: warningCount,
      errors,
      warnings,
    },
    null,
    2
  ) + "\n"
);
