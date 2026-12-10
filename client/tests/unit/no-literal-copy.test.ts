import { readdirSync, readFileSync } from "node:fs"
import { join, relative } from "node:path"

import ts from "typescript"
import { describe, expect, it } from "vitest"

const SRC = join(import.meta.dirname, "../../src")

/** Files that are the copy itself, or are not shown to users. */
const SKIPPED = [
  /^i18n\/messages\//,
  /^features\/legal\/privacy\.\w+\.tsx$/,
  /^mocks\//,
]

/** Text that reads the same in every language: names, notation and the mock's demo account. */
const ALLOWED = new Set(["p.&nbsp;", "n =", "demo@docchat.dev", "docchat-demo"])

/** Attributes a screen reader or a tooltip reads aloud. */
const READ_ATTRIBUTES = new Set(["aria-label", "title", "placeholder", "alt"])

const LETTER = /\p{L}/u

function tsxFiles(dir: string): string[] {
  return readdirSync(dir, { withFileTypes: true }).flatMap((entry) => {
    const path = join(dir, entry.name)
    if (entry.isDirectory()) return tsxFiles(path)
    return entry.name.endsWith(".tsx") ? [path] : []
  })
}

function literalText(node: ts.Node | undefined): string | undefined {
  if (!node) return undefined
  if (ts.isStringLiteral(node) || ts.isNoSubstitutionTemplateLiteral(node))
    return node.text
  if (ts.isTemplateExpression(node)) return node.head.text
  if (ts.isJsxExpression(node)) return literalText(node.expression)
  return undefined
}

function isCopy(text: string | undefined): text is string {
  const trimmed = text?.trim()
  return !!trimmed && LETTER.test(trimmed) && !ALLOWED.has(trimmed)
}

/** Every piece of literal copy in a file, as `path:line "text"`. */
function literalCopy(path: string): string[] {
  const source = ts.createSourceFile(
    path,
    readFileSync(path, "utf8"),
    ts.ScriptTarget.Latest,
    true,
    ts.ScriptKind.TSX
  )
  const found: string[] = []
  const report = (node: ts.Node, text: string) => {
    const { line } = source.getLineAndCharacterOfPosition(node.getStart())
    found.push(`${relative(SRC, path)}:${line + 1} "${text.trim()}"`)
  }
  const visit = (node: ts.Node) => {
    if (ts.isJsxText(node) && isCopy(node.text)) report(node, node.text)
    if (
      ts.isJsxAttribute(node) &&
      READ_ATTRIBUTES.has(node.name.getText(source))
    ) {
      const text = literalText(node.initializer)
      if (isCopy(text)) report(node, text)
    }
    ts.forEachChild(node, visit)
  }
  visit(source)
  return found
}

describe("the UI's copy", () => {
  it("lives in the dictionaries, not in the components", () => {
    const files = tsxFiles(SRC).filter(
      (path) => !SKIPPED.some((skip) => skip.test(relative(SRC, path)))
    )
    expect(files.length).toBeGreaterThan(50)
    expect(files.flatMap(literalCopy)).toEqual([])
  })
})
