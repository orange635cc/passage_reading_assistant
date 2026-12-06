// r13 动态推荐纯函数（spec AR-47/48、AP-11/12、design 3.1.3-C）：
// 端上派生、零网络、零存储；Suggestion 固定字段 {id,label,text,paperIds,kind}。

const UNSAFE_TEXT_RE = /(删除|删掉|移除|清空|清掉|生成正文|续写|扩写|全文翻译|润色)/;

function paperIdOf(paper) {
  if (!paper || typeof paper !== "object") return null;
  const id = paper.paper_id || paper.paperId || paper.id;
  return typeof id === "string" && id ? id : null;
}

export function isSafeSuggestion(suggestion, readableIds) {
  if (!suggestion || typeof suggestion !== "object") return false;
  const text = typeof suggestion.text === "string" ? suggestion.text : "";
  const label = typeof suggestion.label === "string" ? suggestion.label : "";
  if (!text.trim() || !label.trim()) return false;
  if (UNSAFE_TEXT_RE.test(text) || UNSAFE_TEXT_RE.test(label)) return false;
  const ids = suggestion.paperIds;
  if (ids === null || ids === undefined) return true;
  if (!Array.isArray(ids)) return false;
  if (!Array.isArray(readableIds)) return false;
  const readable = new Set(readableIds);
  for (const id of ids) {
    if (typeof id !== "string" || !id || !readable.has(id)) return false;
  }
  return true;
}

function buildCandidates({ readableIds, tab, scopeIds }) {
  const out = [];
  const ids = Array.isArray(scopeIds) ? scopeIds.filter((id) => readableIds.includes(id)) : null;
  const single = ids && ids.length === 1 ? ids[0] : null;
  const multi = ids && ids.length >= 2 ? ids.slice() : null;

  out.push({
    id: "generic:overview",
    kind: "generic",
    label: "梳理本批论文",
    text: "简要梳理本批次论文的主题与结构",
    paperIds: null,
    tab: "papers",
    priority: 1,
    keywords: ["梳理", "主题", "结构"],
  });
  out.push({
    id: "generic:list",
    kind: "generic",
    label: "列出论文清单",
    text: "列出本批次论文的清单与状态",
    paperIds: null,
    tab: "papers",
    priority: 0,
    keywords: ["清单", "状态"],
  });

  if (!readableIds.length) return out;

  if (single) {
    out.push({
      id: "speed:" + single,
      kind: "speed_read",
      label: "速读这篇",
      text: "速读 " + single,
      paperIds: [single],
      tab: "card",
      priority: 3,
      keywords: ["速读"],
    });
    out.push({
      id: "qa_concl:" + single,
      kind: "qa",
      label: "这篇的结论",
      text: single + " 的主要结论是什么？",
      paperIds: [single],
      tab: "qa",
      priority: 2,
      keywords: ["结论"],
    });
    out.push({
      id: "meta:" + single,
      kind: "meta",
      label: "这篇的元数据",
      text: single + " 的作者、年份与发表信息",
      paperIds: [single],
      tab: "meta",
      priority: 2,
      keywords: ["作者", "年份", "元数据"],
    });
    if (tab === "qa") {
      out.push({
        id: "qa_contrib:" + single,
        kind: "qa",
        label: "主要贡献",
        text: single + " 的主要贡献是什么？",
        paperIds: [single],
        tab: "qa",
        priority: 3,
        keywords: ["贡献"],
      });
      out.push({
        id: "qa_evidence:" + single,
        kind: "qa",
        label: "关键证据",
        text: single + " 用哪些证据支撑结论？",
        paperIds: [single],
        tab: "qa",
        priority: 2,
        keywords: ["证据"],
      });
    }
  }

  if (multi) {
    const key = multi.join(",");
    out.push({
      id: "cmp:method:" + key,
      kind: "compare",
      label: "比较这几篇",
      text: "比较这几篇论文的方法与结论",
      paperIds: multi.slice(),
      tab: "compare",
      priority: 3,
      keywords: ["比较", "方法", "结论"],
    });
    out.push({
      id: "cmp:diff:" + key,
      kind: "compare",
      label: "结论差异",
      text: "这几篇论文的核心结论有什么差异？",
      paperIds: multi.slice(),
      tab: "compare",
      priority: 2,
      keywords: ["差异", "结论"],
    });
    out.push({
      id: "cmp:meta:" + key,
      kind: "meta",
      label: "元数据对比",
      text: "列出这几篇论文的作者和年份",
      paperIds: multi.slice(),
      tab: "meta",
      priority: 1,
      keywords: ["作者", "年份"],
    });
    if (tab === "qa") {
      out.push({
        id: "qa_common:" + key,
        kind: "qa",
        label: "共同观点",
        text: "这几篇论文有哪些共同观点？",
        paperIds: multi.slice(),
        tab: "qa",
        priority: 3,
        keywords: ["共同", "观点"],
      });
    }
  }
  return out;
}

function sortByRelevance(candidates, ctx) {
  const tab = ctx && typeof ctx.tab === "string" ? ctx.tab : "papers";
  const scopeIds = ctx && Array.isArray(ctx.scopeIds) ? new Set(ctx.scopeIds) : null;
  const recent = (ctx && Array.isArray(ctx.recentMessages) ? ctx.recentMessages : [])
    .slice(-5)
    .map((message) => (message && typeof message.text === "string" ? message.text : ""))
    .join(" ");
  const score = (candidate) => {
    let total = 0;
    if (candidate.tab && candidate.tab === tab) total += 3;
    if (
      scopeIds &&
      Array.isArray(candidate.paperIds) &&
      candidate.paperIds.length &&
      candidate.paperIds.every((id) => scopeIds.has(id))
    ) {
      total += 2;
    }
    if (typeof candidate.priority === "number") total += candidate.priority;
    if (recent && Array.isArray(candidate.keywords) && candidate.keywords.some((w) => w && recent.includes(w))) {
      total += 1;
    }
    return total;
  };
  return candidates
    .map((candidate, index) => ({ candidate, index, score: score(candidate) }))
    .sort((a, b) => b.score - a.score || a.index - b.index)
    .map((item) => item.candidate);
}

export function rotateCursor(cursor, poolSize, step = 3) {
  const size = Math.max(0, Math.floor(Number(poolSize) || 0));
  if (size === 0) return 0;
  const current = Math.floor(Number(cursor) || 0);
  const advance = Math.floor(Number(step) || 0);
  return (((current + advance) % size) + size) % size;
}

export function rotateAndTake(pool, cursor, take = 3, exclude = []) {
  const list = Array.isArray(pool) ? pool : [];
  const size = list.length;
  if (size === 0) return { picked: [], exhausted: false, cursor: 0 };
  const count = Math.max(0, Math.min(Math.floor(Number(take) || 0), size));
  const excluded = new Set(Array.isArray(exclude) ? exclude : []);
  const start = ((Math.floor(Number(cursor) || 0) % size) + size) % size;
  const picked = [];
  let index = start;
  let scanned = 0;
  while (picked.length < count && scanned < size) {
    const item = list[index];
    if (item && !excluded.has(item.id)) picked.push(item);
    index = (index + 1) % size;
    scanned += 1;
  }
  let exhausted = false;
  if (picked.length < count) {
    exhausted = true;
    const pickedIds = new Set(picked.map((item) => item.id));
    index = start;
    for (let i = 0; i < size && picked.length < count; i += 1) {
      const item = list[index];
      if (item && !pickedIds.has(item.id)) {
        picked.push(item);
        pickedIds.add(item.id);
      }
      index = (index + 1) % size;
    }
  }
  const nextCursor = (start + count) % size;
  return { picked, exhausted, cursor: nextCursor };
}

export function deriveSuggestions(input) {
  if (!input || typeof input !== "object") return [];
  const papers = Array.isArray(input.papers) ? input.papers : [];
  const readable = papers.filter((paper) => paper && paper.status === "readable" && paperIdOf(paper));
  const readableIds = readable.map((paper) => paperIdOf(paper));
  const tab = typeof input.tab === "string" ? input.tab : "papers";
  const scope = input.scope && typeof input.scope === "object" ? input.scope : { mode: "passive", ids: null };
  const scopeIds = Array.isArray(scope.ids) ? scope.ids.slice() : null;
  const candidates = buildCandidates({ readableIds, tab, scopeIds });
  const seenId = new Set();
  const seenText = new Set();
  const unique = [];
  for (const candidate of candidates) {
    if (!isSafeSuggestion(candidate, readableIds)) continue;
    if (seenId.has(candidate.id) || seenText.has(candidate.text)) continue;
    seenId.add(candidate.id);
    seenText.add(candidate.text);
    unique.push(candidate);
  }
  const sorted = sortByRelevance(unique, {
    tab,
    scopeIds,
    recentMessages: input.recentMessages,
  });
  const { picked } = rotateAndTake(sorted, input.cursor, 3, input.exclude);
  return picked.slice(0, 3).map((candidate) => ({
    id: candidate.id,
    label: candidate.label,
    text: candidate.text,
    paperIds: Array.isArray(candidate.paperIds) ? candidate.paperIds.slice() : null,
    kind: candidate.kind,
  }));
}