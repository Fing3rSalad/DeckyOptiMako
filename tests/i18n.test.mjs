import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import ts from "typescript";
import catalog from "../src/translations.json" with { type: "json" };
import { followSteam, language, localeFor, message, subscribeLanguage, t } from "../src/i18n.ts";
import { backupSize, partitionHint, generationTypes, pages, menuShortcuts } from "../src/model.ts";

test("Backup preview formats sizes in each supported language", async () => {
  for (const [locale,unit] of [["french","Mio"],["english","MiB"],["spanish","MiB"],["german","MiB"]]) {
    await select(locale);
    assert.equal(backupSize(446236 * 1024), (locale === "english" ? "435.8 " : "435,8 ") + unit);
    assert.ok(t("Libérer environ {0} ?", backupSize(1024)).includes(backupSize(1024)));
  }
  await select("french");
});

const select = async value => {
  followSteam({ GetCurrentLanguage: async () => value });
  await Promise.resolve();
};

test("Steam language names, regional codes and unsupported languages", () => {
  for (const [locale, names] of Object.entries({
    fr: ["french", "fr-CA"], de: ["German", "de_DE"], es: ["spanish", "latam", "es-MX"],
    en: ["english", "en-US", "italian", ""],
  })) for (const name of names) assert.equal(localeFor(name), locale);
});

test("Switching Steam language refreshes labels without changing profile values or navigation", async () => {
  const events = [];
  const unsubscribe = subscribeLanguage(() => events.push(language()));
  for (const [name, component, fixed, shortcut] of [
    ["english", "Components", "Fixed", "Insert"], ["latam", "Componentes", "Fijo", "Insert"],
    ["german", "Komponenten", "Fest", "Einfg"], ["french", "Composants", "Fixe", "Inser"],
  ]) {
    await select(name);
    await select(name);
    assert.equal(t(pages[3]), component);
    assert.equal(t(generationTypes[0].label), fixed);
    assert.equal(generationTypes[0].data, "fixed");
    assert.equal(pages[2], "Shaders");
    assert.equal(pages[3], "Composants");
    assert.equal(menuShortcuts()[0][1], shortcut);
  }
  unsubscribe();
  await select("english");
  assert.deepEqual(events, ["en", "es", "de", "fr"]);
});

test("Late replies, unload and unavailable Steam settings", async () => {
  let resolve;
  const settings = { GetCurrentLanguage: () => new Promise(done => { resolve = done; }) };
  followSteam(settings);
  await select("german");
  resolve("french");
  await Promise.resolve();
  assert.equal(language(), "de");
  const stop = followSteam(settings);
  stop();
  resolve("spanish");
  await Promise.resolve();
  assert.equal(language(), "de");
  followSteam({ GetCurrentLanguage() { throw Error("offline"); } });
  assert.equal(language(), "en");
});

test("Diagnostics retain file names, numeric parameters and recovery paths", async () => {
  await select("english");
  assert.match(partitionHint({min: 24, max: 143, value: 60}, false), /144 FPS ×2\.4\./);
  assert.equal(message("dxgi.dll existe déjà. Choisis un autre hook."), "dxgi.dll already exists. Choose another hook.");
  assert.equal(message("Retour arrière incomplet (foo.dll). Récupération dans /home/Été"), "Incomplete rollback (foo.dll). Recovery in /home/Été");
  assert.equal(message("Échec du réglage MAKO."), "Could not change MAKO setting.");
  assert.equal(t(" · Hors Steam"), " · Non-Steam");
  assert.equal(message("unknown {0} $&"), "unknown {0} $&");
  await select("french");
  assert.equal(t("Fréquence estimée · {0} Hz", 144), "Fréquence estimée · 144 Hz");
});

test("All literals passed to t have three translations with the same placeholders", () => {
  const params = text => (text.match(/\{\d+\}/g) ?? []).sort();
  for (const [source, translations] of Object.entries(catalog)) {
    assert.equal(translations.length, 3);
    for (const text of translations) {
      assert.ok(text.trim().length);
      assert.deepEqual(params(text), params(source), source);
    }
  }
  for (const file of ts.sys.readDirectory("src", [".tsx", ".ts"])) {
    const ast = ts.createSourceFile(file, readFileSync(file, "utf8"), ts.ScriptTarget.Latest);
    function visit(node) {
      if (ts.isCallExpression(node) && ts.isIdentifier(node.expression) && node.expression.text === "t") {
        const key = node.arguments[0];
        if (ts.isStringLiteral(key)) assert.ok(Object.hasOwn(catalog, key.text.trim()), file + " " + key.text);
      }
      ts.forEachChild(node, visit);
    }
    visit(ast);
  }
});
