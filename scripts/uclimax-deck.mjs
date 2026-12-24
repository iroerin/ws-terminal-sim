#!/usr/bin/env node
// Resolve a U-CLIMAX shared deck link/code into a ws-sim import list.
// Read-only with respect to U-CLIMAX and ws-sim: this script only fetches the
// public shared-deck API and writes local temporary artifacts.
//
// Usage:
//   node uclimax-deck.mjs <deck-url-or-code> [--out <directory>]

import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import zlib from 'node:zlib';
import { createRequire } from 'node:module';

const require = createRequire(import.meta.url);
const { uncrush } = require('./uclimax-crush.cjs');

const USER_AGENT = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36';
const SOURCE_ORIGIN = 'https://www.uclimax.top';

function usage() {
  return [
    'Usage: node uclimax-deck.mjs <uclimax-deck-url-or-code> [--out <directory>]',
    'Example: node uclimax-deck.mjs https://www.uclimax.top/decks/NA9MTK',
    'Output: one JSON object on stdout; import.txt is written for ws-sim.dev.',
  ].join('\n');
}

function parseArgs(argv) {
  let input = null;
  let outDir = null;
  for (let i = 0; i < argv.length; i++) {
    const arg = argv[i];
    if (arg === '--help' || arg === '-h') {
      console.log(usage());
      process.exit(0);
    } else if (arg === '--out') {
      if (i + 1 >= argv.length) throw new Error('--out needs a directory path');
      outDir = argv[++i];
    } else if (arg.startsWith('-')) {
      throw new Error(`unknown option: ${arg}`);
    } else if (input === null) {
      input = arg;
    } else {
      throw new Error('provide exactly one U-CLIMAX deck link or code');
    }
  }
  if (!input) throw new Error(usage());
  return { input, outDir };
}

function extractCode(input) {
  const value = input.trim();
  if (/^[A-Za-z0-9_-]{4,64}$/.test(value)) return { code: value, sourceUrl: `${SOURCE_ORIGIN}/share-decks/${value}` };
  let url;
  try {
    url = new URL(/^[a-z][a-z0-9+.-]*:\/\//i.test(value) ? value : `https://${value}`);
  } catch {
    throw new Error('not a valid U-CLIMAX deck link or code');
  }
  if (url.protocol !== 'https:' && url.protocol !== 'http:') {
    throw new Error('U-CLIMAX link must be an http(s) URL');
  }
  if (!(url.hostname === 'uclimax.top' || url.hostname.endsWith('.uclimax.top'))) {
    throw new Error(`expected a uclimax.top deck link, got host ${url.hostname}`);
  }
  const match = url.pathname.match(/^\/(?:decks|share-decks)\/([A-Za-z0-9_-]+)\/?$/);
  if (!match) throw new Error('U-CLIMAX link must look like https://www.uclimax.top/share-decks/<CODE> or https://www.uclimax.top/decks/<CODE>');
  return { code: match[1], sourceUrl: `${SOURCE_ORIGIN}/share-decks/${match[1]}` };
}

async function fetchSharedDeck(code) {
  const apiUrl = `${SOURCE_ORIGIN}/api/shared-decks/${encodeURIComponent(code)}`;
  let response;
  try {
    response = await fetch(apiUrl, {
      headers: {
        'User-Agent': USER_AGENT,
        'Accept': 'application/json, text/plain, */*',
        'Referer': `${SOURCE_ORIGIN}/decks/${code}`,
      },
      signal: AbortSignal.timeout(30000),
    });
  } catch (error) {
    throw new Error(`could not reach U-CLIMAX API: ${error.message}`);
  }
  if (response.status === 404) throw new Error(`U-CLIMAX deck ${code} was not found (HTTP 404)`);
  if (!response.ok) throw new Error(`U-CLIMAX API returned HTTP ${response.status}`);
  try {
    return await response.json();
  } catch {
    throw new Error('U-CLIMAX API did not return JSON');
  }
}

function decodeDeckData(deckData) {
  if (!Array.isArray(deckData) || deckData.length === 0) {
    throw new Error('U-CLIMAX response has no compressed deck_data array');
  }
  let compressed;
  let ungzipped;
  let jsonText;
  try {
    compressed = Buffer.from(deckData);
    ungzipped = zlib.gunzipSync(compressed).toString('utf8');
    jsonText = uncrush(ungzipped);
  } catch (error) {
    throw new Error(`could not decode U-CLIMAX deck_data: ${error.message}`);
  }
  try {
    return { raw: JSON.parse(jsonText), ungzipped };
  } catch (error) {
    throw new Error(`decoded U-CLIMAX data is not valid JSON: ${error.message}`);
  }
}

function normalizeDeck(apiDeck) {
  const raw = decodeDeckData(apiDeck.deck_data);
  const entries = Array.isArray(raw.raw)
    ? raw.raw.map((card, index) => [String(index), card])
    : Object.entries(raw.raw);
  if (entries.length === 0) throw new Error('decoded U-CLIMAX deck is empty or has an unexpected shape');

  const byId = new Map();
  for (const [key, card] of entries) {
    if (!card || typeof card !== 'object') throw new Error(`decoded card ${key} is not an object`);
    const id = String(card.id ?? key).trim();
    const quantity = Number(card.quantity);
    if (!id || !Number.isInteger(quantity) || quantity <= 0) {
      throw new Error(`decoded card ${key} has an invalid id or quantity`);
    }
    const previous = byId.get(id);
    if (previous) {
      previous.quantity += quantity;
    } else {
      byId.set(id, { ...card, id, quantity });
    }
  }

  const cards = [...byId.values()].sort((a, b) => (a.id < b.id ? -1 : a.id > b.id ? 1 : 0));
  const totals = {
    characters: 0,
    events: 0,
    climaxes: 0,
    other: 0,
    colors: {},
    levels: {},
  };
  for (const card of cards) {
    const quantity = card.quantity;
    if (card.type === '角色卡') totals.characters += quantity;
    else if (card.type === '事件卡') totals.events += quantity;
    else if (card.type === '高潮卡') totals.climaxes += quantity;
    else totals.other += quantity;
    const color = String(card.color ?? '未知');
    totals.colors[color] = (totals.colors[color] ?? 0) + quantity;
    const level = String(card.level ?? '未知');
    totals.levels[level] = (totals.levels[level] ?? 0) + quantity;
  }
  const totalCards = cards.reduce((sum, card) => sum + card.quantity, 0);
  const seriesPrefixes = [...new Set(cards.map((card) => card.id.split('/')[0]).filter(Boolean))].sort();
  const warnings = [];
  if (totalCards !== 50) warnings.push(`deck has ${totalCards} cards, not 50`);
  if (totals.climaxes > 8) warnings.push(`deck has ${totals.climaxes} climax cards, more than 8`);
  if (totals.colors && Object.keys(totals.colors).length > 4) warnings.push('deck uses more than four colors');

  const importText = `${cards.map((card) => `${card.quantity} ${card.id}`).join('\n')}\n`;
  return {
    raw: raw.raw,
    cards,
    totals,
    totalCards,
    seriesPrefixes,
    warnings,
    importText,
  };
}

async function main() {
  const { input, outDir } = parseArgs(process.argv.slice(2));
  const { code, sourceUrl } = extractCode(input);
  const apiDeck = await fetchSharedDeck(code);
  const normalized = normalizeDeck(apiDeck);

  const dir = path.resolve(outDir ?? path.join(os.tmpdir(), 'uclimax-ws-import', code));
  fs.mkdirSync(dir, { recursive: true });
  const decodedFile = path.join(dir, 'decoded.json');
  const importFile = path.join(dir, 'import.txt');
  fs.writeFileSync(decodedFile, `${JSON.stringify(normalized.raw, null, 2)}\n`, 'utf8');
  fs.writeFileSync(importFile, normalized.importText, 'utf8');

  const result = {
    sourceUrl,
    code,
    deckName: String(apiDeck.deck_name ?? '').replace(/^\uFEFF/, ''),
    seriesId: apiDeck.series_id ?? null,
    seriesPrefixes: normalized.seriesPrefixes,
    seriesSearch: apiDeck.series_id ?? normalized.seriesPrefixes[0] ?? null,
    gameType: apiDeck.game_type ?? null,
    uniqueCards: normalized.cards.length,
    totalCards: normalized.totalCards,
    characters: normalized.totals.characters,
    events: normalized.totals.events,
    climaxes: normalized.totals.climaxes,
    otherCards: normalized.totals.other,
    colors: normalized.totals.colors,
    levels: normalized.totals.levels,
    warnings: normalized.warnings,
    cards: normalized.cards.map((card) => ({
      id: card.id,
      quantity: card.quantity,
      type: card.type,
      color: card.color,
      level: card.level,
      cost: card.cost,
    })),
    importText: normalized.importText,
    importFile,
    decodedFile,
    outDir: dir,
  };
  fs.writeFileSync(path.join(dir, 'summary.json'), `${JSON.stringify(result, null, 2)}\n`, 'utf8');
  console.log(JSON.stringify(result, null, 2));
}

main().catch((error) => {
  console.error(`uclimax-deck: ${error.message}`);
  process.exit(1);
});
