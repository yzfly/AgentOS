  const attributes = ["placeholder", "aria-label", "title"];
  const labels = attributes.map(key => "[" + key + "]").join(",");
  function updateText(node) {
    if (node.parentElement?.closest(excluded)) return;
    let source = originals.get(node) || node.nodeValue;
    if (node.nodeValue !== source && node.nodeValue !== translate(source)) source = node.nodeValue;
    const translated = translate(source);
    if (!translated) { originals.delete(node); return; }
    originals.set(node, source);
    const value = language === "zh" ? translated : source;
    if (node.nodeValue !== value) node.nodeValue = value;
  }
  function updateLabel(node, key) {
    const saved = "data-i18n-" + key;
    const now = node.getAttribute(key);
    if (now === null) { node.removeAttribute(saved); return; }
    if (node.closest(excluded) && node.id !== "input" && node.tagName !== "BUTTON" && !node.classList.contains("d-num")) return;
    const before = node.getAttribute(saved);
    const source = before && (before === now || translate(before) === now) ? before : now;
    const translated = translate(source);
    if (!translated) { if (before !== null) node.removeAttribute(saved); return; }
    if (before !== source) node.setAttribute(saved, source);
    const shown = language === "zh" ? translated : source;
    if (shown !== now) node.setAttribute(key, shown);
  }
  function subtree(root) {
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    while (walker.nextNode()) updateText(walker.currentNode);
    if (root.matches(labels)) for (const key of attributes) updateLabel(root, key);
    for (const node of root.querySelectorAll(labels)) {
      for (const key of attributes) updateLabel(node, key);
    }
  }
  // A reply can change on every frame. Only revisit controls affected by
  // this batch. An explicit language change still refreshes all controls.
  const pending = new Set();
  const changed = new Map();
  function refresh() {
    scheduled = false;
    for (const node of pending) {
      if (!node.isConnected) continue;
      if (node.nodeType === Node.TEXT_NODE) {
        if (node.parentElement?.closest(roots)) updateText(node);
      } else if (node.nodeType === Node.ELEMENT_NODE) {
        if (node.closest(roots)) subtree(node);
        else for (const root of node.querySelectorAll(roots)) subtree(root);
      }
    }
    for (const [node, keys] of changed) {
      if (node.isConnected && node.closest(roots)) for (const key of keys) updateLabel(node, key);
    }
    changed.clear();
    pending.clear();
  }
  const observer = new MutationObserver(records => {
    for (const record of records) {
      if (record.type === "attributes") {
        let keys = changed.get(record.target);
        if (!keys) changed.set(record.target, keys = new Set());
        keys.add(record.attributeName);
      } else if (record.type === "characterData") pending.add(record.target);
      else for (const child of record.addedNodes) pending.add(child);
    }
    if (!scheduled && (pending.size || changed.size)) {
      scheduled = true;
      requestAnimationFrame(refresh);
    }
  });
  observer.observe(document.body, { childList: true, subtree: true, characterData: true,
    attributes: true, attributeFilter: attributes });
  function update() {
    for (const root of document.querySelectorAll(roots)) subtree(root);
  }
