(function () {
  "use strict";

  var cyInstance = null;
  var graphNeedsFit = false;
  var pollTimer = null;
  var pollVersion = 0;
  var exportPending = false;
  var playTimer = null;
  var activeGeneration = 0;
  var reviewData = null;
  var activeFindingId = null;
  var openFindingMenu = null;
  var automatonData = null;
  var traceData = null;
  var traceStepIndex = 0;
  var selectedPatternId = "COMBINED";
  var selectedStage = "minimized_dfa";
  var catalogSummaryData = null;
  var docxPreviewGeneration = 0;
  var docxPreviewTimer = null;
  var docxPreviewRequestPending = false;
  var docxPreviewLoading = false;
  var docxPreviewStatus = null;
  var docxPageVersion = 0;
  var docxPageIndex = 0;
  var docxPageReady = false;
  var docxPageLoading = false;
  var docxWantPages = false;

  window.__PRIVATAPH_STATE__ = {
    ready: false,
    error: null,
    cytoscapeVersion: typeof window.cytoscape === "function" ? window.cytoscape.version : null,
    apiKeys: [],
    externalAssetCount: 0,
    storageStatus: "unchecked",
    generation: 0,
    reviewLoaded: false,
    findingCount: 0,
    nodeCount: 0,
    edgeCount: 0,
    bbox: { w: 0, h: 0 },
    traceIndex: 0,
    traceTotal: 0,
    traceFindingId: null,
    traceReady: false
  };

  function el(id) {
    return document.getElementById(id);
  }

  function setText(id, value) {
    var node = el(id);
    if (node) {
      node.textContent = String(value);
    }
  }

  function clearChildren(node) {
    while (node && node.firstChild) {
      node.removeChild(node.firstChild);
    }
  }

  function showError(message) {
    var banner = el("error-banner");
    if (banner) {
      banner.textContent = String(message);
      banner.hidden = false;
    }
    window.__PRIVATAPH_STATE__.error = String(message);
  }

  function hideError() {
    var banner = el("error-banner");
    if (banner) {
      banner.textContent = "";
      banner.hidden = true;
    }
    window.__PRIVATAPH_STATE__.error = null;
  }

  function showPreviewCleanupError(error) {
    if (!error) { return; }
    var banner = el("preview-cleanup-error-banner");
    if (banner.textContent !== error.message) { banner.textContent = error.message; }
    banner.hidden = false;
  }

  function showInfo(message) {
    var banner = el("info-banner");
    if (banner) {
      banner.textContent = String(message);
      banner.hidden = false;
    }
  }

  function hideInfo() {
    var banner = el("info-banner");
    if (banner) {
      banner.textContent = "";
      banner.hidden = true;
    }
  }

  function getApi() {
    return window.pywebview && window.pywebview.api ? window.pywebview.api : null;
  }

  function inspectStorageStatus() {
    try {
      var len = window.localStorage.length;
      return len === 0 ? "empty" : "non_empty:" + String(len);
    } catch (err) {
      return "opaque_origin_blocked";
    }
  }

  function countExternalAssets() {
    return document.querySelectorAll("script[src], link[href], img[src]").length;
  }

  function setStatusBadge(stateStr) {
    var badge = el("meta-status-badge");
    if (!badge) {
      return;
    }
    badge.textContent = stateStr;
    badge.className = "badge";
    if (stateStr === "BUSY" || stateStr === "CANCELLING") {
      badge.classList.add("badge-busy");
    } else if (stateStr === "READY") {
      badge.classList.add("badge-ready");
    } else if (stateStr === "FAILED") {
      badge.classList.add("badge-failed");
    } else {
      badge.classList.add("badge-idle");
    }
  }

  function switchTab(tabName) {
    closeFindingMenu(false);
    var isReview = tabName === "review";
    el("tab-btn-review").classList.toggle("active", isReview);
    el("tab-btn-automata").classList.toggle("active", !isReview);
    el("tab-btn-review").setAttribute("aria-selected", String(isReview));
    el("tab-btn-automata").setAttribute("aria-selected", String(!isReview));
    el("tab-btn-review").tabIndex = isReview ? 0 : -1;
    el("tab-btn-automata").tabIndex = isReview ? -1 : 0;
    el("workspace-tabs").classList.toggle("automata-selected", !isReview);
    el("panel-review").hidden = !isReview;
    el("panel-automata").hidden = isReview;
    if (!isReview && cyInstance) {
      cyInstance.resize();
      if (graphNeedsFit) { fitGraphView(); }
    }
  }

  function updateInputLayout() {
    var format = document.querySelector('input[name="input-format"]:checked').value;
    var paste = format === "txt" && document.querySelector('input[name="input-method"]:checked').value === "paste";
    el("text-input-options").hidden = format !== "txt";
    el("file-input-area").hidden = paste;
    el("paste-input-area").hidden = !paste;
    el("btn-open-file").hidden = format !== "txt";
    el("btn-open-docx").hidden = format !== "docx";
    el("btn-open-pdf").hidden = format !== "pdf";
    setText("file-input-title", "Choose a " + format.toUpperCase() + " document");
    setText("file-input-description", format === "txt" ? "Select a UTF-8 text file from your device." :
      "Select a " + format.toUpperCase() + " file from your device.");
  }

  function fitGraphView() {
    if (!cyInstance) { return; }
    cyInstance.resize();
    cyInstance.fit(undefined, 20);
    graphNeedsFit = false;
  }

  function updateGraphZoomControls() {
    el("btn-graph-zoom-in").disabled = !cyInstance || cyInstance.zoom() >= cyInstance.maxZoom();
    el("btn-graph-zoom-out").disabled = !cyInstance || cyInstance.zoom() <= cyInstance.minZoom();
  }

  function zoomGraph(factor) {
    if (!cyInstance) { return; }
    var level = Math.max(cyInstance.minZoom(), Math.min(cyInstance.maxZoom(), cyInstance.zoom() * factor));
    cyInstance.zoom({ level: level, renderedPosition: { x: cyInstance.width() / 2, y: cyInstance.height() / 2 } });
  }

  function updateGraphControls() {
    var available = cyInstance !== null;
    updateGraphZoomControls();
    var arrowOpacity = Number(el("range-arrow-opacity").value) / 100;
    var labelOpacity = Number(el("range-arrow-label-opacity").value) / 100;
    el("range-arrow-opacity").disabled = !available;
    el("range-arrow-label-opacity").disabled = !available;
    el("range-state-gap").disabled = !available;
    ["range-state-spacing", "range-state-size", "range-state-name-size", "range-transition-label-size"].forEach(function (id) {
      el(id).disabled = !available;
    });
    setText("arrow-opacity-value", el("range-arrow-opacity").value + "%");
    setText("arrow-label-opacity-value", el("range-arrow-label-opacity").value + "%");
    el("btn-graph-fit").disabled = !available;
    el("select-graph-state").disabled = !available;
    var hiddenParts = [];
    var selectedStateId = el("select-graph-state").value;
    var hasTraceEdge = available && cyInstance.edges(".active-edge").length > 0;
    var scope = selectedStateId || hasTraceEdge ? "Unrelated " : "";
    if (arrowOpacity === 0) { hiddenParts.push(scope + "arrows hidden"); }
    if (labelOpacity === 0) { hiddenParts.push(scope + "arrow labels hidden"); }
    if (hasTraceEdge && hiddenParts.length) { hiddenParts.push("Current trace arrow and label are fully visible"); }
    setText("graph-transitions-hidden", hiddenParts.join(". "));
    el("graph-transitions-hidden").hidden = !available || !hiddenParts.length;
    el("graph-selection-status").hidden = true;
    el("graph-selection-legend").hidden = true;
    if (!available) { el("graph-name-size-limit").hidden = true; }
    setText("graph-selection-status", "");
    if (available) {
      var edges = cyInstance.edges();
      edges.removeClass("incoming-edge outgoing-edge loop-edge");
      edges.style({
        "line-opacity": arrowOpacity,
        // Cytoscape clears beneath translucent arrowheads, even at zero opacity.
        "target-arrow-shape": arrowOpacity === 0 ? "none" : "triangle",
        "z-index": 0,
        "text-opacity": labelOpacity,
        "text-background-opacity": 0.9 * labelOpacity
      });
      var selected = cyInstance.getElementById(selectedStateId);
      if (selected.length) {
        var incoming = selected.incomers("edge");
        var outgoing = selected.outgoers("edge");
        var loops = incoming.intersection(outgoing);
        incoming.difference(loops).addClass("incoming-edge");
        outgoing.difference(loops).addClass("outgoing-edge");
        loops.addClass("loop-edge");
        incoming.union(outgoing).style({
          "line-opacity": 1,
          "target-arrow-shape": "triangle",
          "z-index": 1,
          "text-opacity": 1,
          "text-background-opacity": 0.9
        });
        setText("graph-selection-status", selectedStateId + " selected: " + incoming.length +
          " incoming, " + outgoing.length + " outgoing; " + loops.length +
          " self-loops (counted in both). Connected arrows and labels are fully visible; others follow the sliders" +
          (hasTraceEdge ? ", except the current trace transition." : "."));
        el("graph-selection-status").hidden = false;
        el("graph-selection-legend").hidden = false;
      }
      cyInstance.edges(".active-edge").style({
        "line-opacity": 1,
        "target-arrow-shape": "triangle",
        "z-index": 2,
        "text-opacity": 1,
        "text-background-opacity": 0.9
      });
    }
  }

  function selectGraphState(stateId) {
    el("select-graph-state").value = stateId;
    showGraphStateDetails(stateId);
    updateGraphControls();
  }

  function applyGraphSizes() {
    if (!cyInstance) { return; }
    var nodes = cyInstance.nodes();
    if (!nodes.length) { return; }
    var size = Number(el("range-state-size").value);
    var requestedFont = Number(el("range-state-name-size").value);
    var context = document.createElement("canvas").getContext("2d");
    var fontSize = Math.max(8, Math.min(requestedFont, size - 8));
    while (fontSize > 8) {
      context.font = fontSize + "px " + nodes.first().style("font-family");
      var labelWidth = nodes.reduce(function (width, node) {
        return Math.max(width, context.measureText(node.data("label")).width);
      }, 1);
      if (labelWidth <= size - 8) { break; }
      fontSize -= 1;
    }
    nodes.style({ "width": size, "height": size, "font-size": fontSize });
    cyInstance.edges().style("font-size", Number(el("range-transition-label-size").value));
    setText("state-size-value", size + " px");
    setText("state-name-size-value", fontSize + " px");
    setText("transition-label-size-value", el("range-transition-label-size").value + " px");
    setText("graph-name-size-limit", requestedFont === fontSize ? "" :
      "Requested " + requestedFont + " px; limited to " + fontSize + " px to fit state IDs inside the circles.");
    el("graph-name-size-limit").hidden = requestedFont === fontSize;
  }

  function applyGraphStateGap() {
    if (!cyInstance) { return; }
    var nodes = cyInstance.nodes();
    var rows = nodes.map(function (node) { return node.scratch("baseGraphPosition").y; }).sort(function (a, b) { return a - b; });
    var rowDistance = Infinity;
    for (var i = 1; i < rows.length; i += 1) {
      var distance = rows[i] - rows[i - 1];
      if (distance > 0.01) { rowDistance = Math.min(rowDistance, distance); }
    }
    var nodeHeight = nodes.reduce(function (height, node) { return Math.max(height, node.outerHeight()); }, 0);
    var scale = Number.isFinite(rowDistance) ? (nodeHeight + Number(el("range-state-gap").value)) / rowDistance : 1;
    var spacing = Number(el("range-state-spacing").value) / 100;
    var xs = nodes.map(function (node) { return node.scratch("baseGraphPosition").x; });
    var centreX = (Math.min.apply(null, xs) + Math.max.apply(null, xs)) / 2;
    var baseHeight = nodes.reduce(function (height, node) { return Math.max(height, node.scratch("baseGraphPosition").height); }, 1);
    var horizontalScale = spacing * nodeHeight / baseHeight;
    // Always use the original layout so repeated adjustments do not accumulate drift.
    nodes.positions(function (node) {
      var base = node.scratch("baseGraphPosition");
      return {
        x: base.x + (base.x - centreX) * (horizontalScale - 1),
        y: rows[0] + (base.y - rows[0]) * scale * spacing
      };
    });
  }

  function showGraphStateDetails(stateId) {
    var node = cyInstance && cyInstance.getElementById(stateId);
    var details = node && node.length ? node.data("details") : "";
    setText("graph-state-details", details);
    el("graph-state-details").hidden = !details;
  }

  function stopPolling() {
    pollVersion += 1;
    if (pollTimer !== null) {
      window.clearInterval(pollTimer);
      pollTimer = null;
    }
  }

  function stopTracePlayback() {
    if (playTimer !== null) {
      window.clearInterval(playTimer);
      playTimer = null;
    }
    var btn = el("btn-trace-play");
    if (btn) {
      btn.textContent = "Play";
    }
  }

  function clearDocumentUiState() {
    closeFindingMenu(false);
    resetDocxPreview();
    stopPolling();
    stopTracePlayback();
    reviewData = null;
    activeFindingId = null;
    setText("active-finding-status", "");
    exportPending = false;
    traceData = null;
    traceStepIndex = 0;

    window.__PRIVATAPH_STATE__.reviewLoaded = false;
    window.__PRIVATAPH_STATE__.findingCount = 0;
    window.__PRIVATAPH_STATE__.traceIndex = 0;
    window.__PRIVATAPH_STATE__.traceTotal = 0;
    window.__PRIVATAPH_STATE__.traceFindingId = null;
    window.__PRIVATAPH_STATE__.traceReady = false;

    setText("review-source-meta", "No active document");
    setText("review-counts", "0 findings");
    setText("op-progress-text", "");
    setText("highlighted-preview", "No active document loaded.");
    setText("sanitized-preview", "No sanitized preview yet.");
    el("highlighted-preview").classList.remove("docx-preview");
    el("sanitized-preview").classList.remove("docx-preview");
    el("docx-preview-note").hidden = true;

    var warningsCard = el("warnings-card");
    if (warningsCard) {
      warningsCard.hidden = true;
    }
    clearChildren(el("warnings-list"));

    var tbody = el("findings-tbody");
    clearChildren(tbody);
    var emptyRow = document.createElement("tr");
    var emptyTd = document.createElement("td");
    emptyTd.setAttribute("colspan", "6");
    emptyTd.className = "muted";
    emptyTd.textContent = "No findings yet.";
    emptyRow.appendChild(emptyTd);
    tbody.appendChild(emptyRow);

    var chkReview = el("chk-review-confirmed");
    chkReview.checked = false;
    chkReview.disabled = true;
    el("btn-confirm-review").disabled = true;
    el("btn-export").disabled = true;
    el("review-error").hidden = true;
    setText("review-error", "");
    el("export-error").hidden = true;
    setText("export-error", "");
    setText("export-status", "");
    updateConfirmGateState();
    el("btn-cancel-op").disabled = true;
    el("btn-close-doc").disabled = true;

    var receiptBox = el("export-receipt-box");
    receiptBox.hidden = true;
    receiptBox.textContent = "";

    var traceScope = el("select-trace-scope");
    clearChildren(traceScope);
    var docOpt = document.createElement("option");
    docOpt.value = "";
    docOpt.textContent = "Document Trace";
    traceScope.appendChild(docOpt);
    traceScope.disabled = true;

    setText("trace-counts", "0 events");
    clearTraceDetails();
    clearChildren(el("trace-list"));
    el("trace-mismatch-notice").hidden = true;
    el("btn-trace-prev").disabled = true;
    el("btn-trace-play").disabled = true;
    el("btn-trace-next").disabled = true;
    el("btn-trace-reset").disabled = true;

    if (cyInstance) {
      cyInstance.elements().removeClass("active-node active-edge trace-dimmed-state");
    }
    el("cy").removeAttribute("title");
    selectGraphState("");
  }

  function appendDocxUnit(container, unit, node, layout) {
    var parent = container;
    if (unit.kind === "table_cell") {
      // The adapter uses tN_rN row IDs, including for adjacent tables.
      var tableId = unit.table_row_id.split("_")[0];
      if (layout.tableId !== tableId) {
        layout.table = document.createElement("table");
        layout.table.className = "docx-table";
        layout.table.setAttribute("aria-label", "Document table " + String(++layout.tableCount));
        layout.body = document.createElement("tbody");
        layout.table.appendChild(layout.body);
        container.appendChild(layout.table);
        layout.tableId = tableId;
        layout.rowId = null;
      }
      if (layout.rowId !== unit.table_row_id) {
        layout.row = document.createElement("tr");
        layout.body.appendChild(layout.row);
        layout.rowId = unit.table_row_id;
        layout.colIndex = null;
      }
      if (layout.colIndex !== unit.table_col_index) {
        layout.cell = document.createElement("td");
        layout.row.appendChild(layout.cell);
        layout.colIndex = unit.table_col_index;
      }
      parent = layout.cell;
    } else {
      layout.tableId = null;
    }

    // Hard-break units share a paragraph ID with an _lN suffix.
    var paragraphId = unit.unit_id.replace(/_l\d+$/, "");
    if (layout.paragraphId !== paragraphId) {
      layout.paragraph = document.createElement("p");
      layout.paragraph.className = "docx-paragraph";
      parent.appendChild(layout.paragraph);
      layout.paragraphId = paragraphId;
    }
    layout.paragraph.appendChild(node);
  }

  function renderSanitizedPreview(data) {
    var container = el("sanitized-preview");
    var isDocx = data.source_format === "docx";
    container.classList.toggle("docx-preview", isDocx);
    if (!isDocx) {
      container.textContent = data.sanitized_preview_text;
      return;
    }
    clearChildren(container);
    var layout = { tableCount: 0 };
    for (var i = 0; i < data.units.length; i += 1) {
      var unit = data.units[i];
      var node = document.createElement("span");
      node.className = "preview-line";
      node.setAttribute("data-unit-id", unit.unit_id);
      node.textContent = unit.redacted_text;
      appendDocxUnit(container, unit, node, layout);
    }
  }

  function resetDocxPreview() {
    if (docxPreviewTimer !== null) { window.clearTimeout(docxPreviewTimer); }
    docxPreviewTimer = null;
    docxPreviewRequestPending = false;
    docxPreviewLoading = false;
    docxPreviewGeneration = 0;
    docxPreviewStatus = null;
    docxPageVersion += 1;
    docxPageIndex = 0;
    docxPageReady = false;
    docxPageLoading = false;
    docxWantPages = false;
    el("docx-page-image").removeAttribute("src");
    el("docx-page-image").alt = "";
    el("docx-preview-tools").hidden = true;
    setText("docx-preview-status", "");
    setText("docx-page-count", "");
    updateDocxView();
  }

  function updateDocxView() {
    var visible = docxWantPages && docxPageReady;
    var loading = docxPreviewLoading;
    el("btn-docx-pages").disabled = loading;
    el("btn-docx-pages").setAttribute("aria-busy", String(loading));
    el("docx-preview-spinner").hidden = !loading;
    el("highlighted-preview").hidden = visible;
    el("docx-page-view").hidden = !visible;
    el("docx-page-controls").hidden = !visible;
    el("docx-page-view").setAttribute("aria-busy", String(docxPageLoading));
    el("btn-docx-pages").setAttribute("aria-pressed", String(docxWantPages));
    el("btn-docx-text").setAttribute("aria-pressed", String(!docxWantPages));
    el("btn-docx-prev").disabled = docxPageLoading || !docxPageReady || docxPageIndex === 0;
    el("btn-docx-next").disabled = docxPageLoading || !docxPageReady || !docxPreviewStatus ||
      docxPageIndex + 1 >= docxPreviewStatus.page_count;
    updateJumpPageButtons();
    updateActiveFinding();
  }

  function failDocxPreview(message) {
    docxPreviewLoading = false;
    docxPreviewRequestPending = false;
    if (docxPreviewStatus && docxPreviewStatus.state === "BUSY") { docxPreviewStatus.state = "FAILED"; }
    docxWantPages = false;
    docxPageLoading = false;
    docxPageReady = false;
    el("docx-page-image").removeAttribute("src");
    setText("docx-preview-status", message +
      (message.toLowerCase().indexOf("extracted text") < 0 ? " Extracted text remains available." : ""));
    updateDocxView();
  }

  function loadDocxPage(index) {
    var gen = docxPreviewGeneration;
    var version = ++docxPageVersion;
    docxPageLoading = true;
    docxPreviewLoading = true;
    setText("docx-page-count", "Loading page " + String(index + 1) + "…");
    updateDocxView();
    getApi().docx_preview_page(gen, index).then(function (resp) {
      if (gen !== activeGeneration || gen !== docxPreviewGeneration || version !== docxPageVersion) { return; }
      if (!resp || !resp.ok || !resp.data || typeof resp.data.image !== "string" ||
          resp.data.image.indexOf("data:image/png;base64,") !== 0) {
        failDocxPreview(resp && resp.error ? resp.error.message : "The original page could not be displayed.");
        return;
      }
      var img = el("docx-page-image");
      img.onload = function () {
        if (gen !== activeGeneration || gen !== docxPreviewGeneration || version !== docxPageVersion) { return; }
        docxPageIndex = index;
        docxPageLoading = false;
        docxPreviewLoading = false;
        docxPageReady = true;
        setText("docx-page-count", "Page " + String(index + 1) + " of " + String(resp.data.page_count));
        updateDocxView();
      };
      img.onerror = function () {
        if (gen === activeGeneration && gen === docxPreviewGeneration && version === docxPageVersion) {
          failDocxPreview("The original page could not be displayed.");
        }
      };
      img.alt = "Original document, page " + String(index + 1) + " of " + String(resp.data.page_count) +
        ". Use Extracted text for accessible highlighted content.";
      img.src = resp.data.image;
      updateDocxView();
    }).catch(function () {
      if (gen === activeGeneration && gen === docxPreviewGeneration && version === docxPageVersion) {
        failDocxPreview("The original page could not be displayed.");
      }
    });
  }

  function pollDocxPreview(gen, start) {
    if (docxPreviewRequestPending) { return; }
    docxPreviewRequestPending = true;
    if (start) { docxPreviewLoading = true; }
    updateDocxView();
    getApi().docx_preview(gen, start).then(function (resp) {
      if (gen !== activeGeneration || gen !== docxPreviewGeneration) { return; }
      docxPreviewRequestPending = false;
      if (!resp || !resp.ok || !resp.data) {
        failDocxPreview(resp && resp.error ? resp.error.message : "Original pages are unavailable.");
        return;
      }
      docxPreviewStatus = resp.data;
      if (resp.data.error && resp.data.error.code === "PREVIEW_CLEANUP_FAILED") {
        showPreviewCleanupError(resp.data.error);
      }
      if (resp.data.state === "BUSY") {
        setText("docx-preview-status", (resp.data.source_format === "pdf" ? "Preparing original PDF pages." :
          "Preparing original pages in Word.") + " Extracted text is shown meanwhile.");
        docxPreviewTimer = window.setTimeout(function () { pollDocxPreview(gen, false); }, 250);
      } else if (resp.data.state === "READY") {
        var message = (resp.data.source_format === "pdf" ? "Original, unredacted PDF pages. " :
          "Original, unredacted content. ") + String(resp.data.mapped_count) +
          (resp.data.mapped_count === 1 ? " finding highlighted." : " findings highlighted.");
        if (resp.data.unmapped_count) {
          message += " " + String(resp.data.unmapped_count) + " could not be mapped; view Extracted text for every finding.";
        }
        if (resp.data.source_format === "pdf") {
          message += " Showing a page does not mean all its content was analyzed; coverage warnings still apply.";
        }
        setText("docx-preview-status", message);
        if (!docxPageReady && !docxPageLoading) { loadDocxPage(0); }
      } else {
        failDocxPreview(resp.data.error ? resp.data.error.message : "Original-page preparation was interrupted.");
      }
      updateDocxView();
    }).catch(function () {
      if (gen === activeGeneration && gen === docxPreviewGeneration) {
        docxPreviewRequestPending = false;
        failDocxPreview("Original pages are unavailable.");
      }
    });
  }

  function setupDocxPreview(data, gen) {
    if (data.source_format !== "docx" && data.source_format !== "pdf") { resetDocxPreview(); return; }
    if (docxPreviewGeneration !== gen) {
      resetDocxPreview();
      docxPreviewGeneration = gen;
      docxWantPages = true;
      pollDocxPreview(gen, true);
    }
    el("docx-preview-tools").hidden = false;
    updateDocxView();
  }

  function renderHighlightedPreview(data) {
    var container = el("highlighted-preview");
    clearChildren(container);
    var isDocx = data.source_format === "docx";
    container.classList.toggle("docx-preview", isDocx);
    el("docx-preview-note").hidden = !isDocx;
    var layout = { tableCount: 0 };

    var findingsByUnit = {};
    for (var i = 0; i < data.findings.length; i += 1) {
      var f = data.findings[i];
      if (!findingsByUnit[f.unit_id]) {
        findingsByUnit[f.unit_id] = [];
      }
      findingsByUnit[f.unit_id].push(f);
    }

    var lastPageIndex = null;
    for (var u = 0; u < data.units.length; u += 1) {
      var unit = data.units[u];
      var unitPageIdx = (unit.anchors && unit.anchors.length && unit.anchors[0].page_index !== null && unit.anchors[0].page_index !== undefined)
        ? unit.anchors[0].page_index
        : null;
      if (unitPageIdx !== null && unitPageIdx !== lastPageIndex) {
        var pageDiv = document.createElement("div");
        pageDiv.className = "page-divider";
        pageDiv.textContent = "Page " + String(unitPageIdx + 1);
        container.appendChild(pageDiv);
        lastPageIndex = unitPageIdx;
      }

      var lineDiv = document.createElement(isDocx ? "span" : "div");
      lineDiv.className = "preview-line";
      lineDiv.setAttribute("data-unit-id", unit.unit_id);

      var numSpan = document.createElement("span");
      numSpan.className = "line-num";
      var firstAnchor = (unit.anchors && unit.anchors.length) ? unit.anchors[0] : null;
      if (unitPageIdx !== null) {
        numSpan.textContent = "P" + String(unitPageIdx + 1) + "\u00b7" + String(u + 1) + ": ";
      } else if (unit.kind === "table_cell" && firstAnchor && firstAnchor.container_id) {
        numSpan.textContent = firstAnchor.container_id + ": ";
      } else {
        numSpan.textContent = String(u + 1) + ": ";
      }
      if (!isDocx) {
        lineDiv.appendChild(numSpan);
      }

      if (unit.soft_joins && unit.soft_joins.length > 0) {
        var hasRunMerge = false;
        var hasWrap = false;
        for (var sj = 0; sj < unit.soft_joins.length; sj += 1) {
          if (unit.soft_joins[sj].reason === "xml_run_merge") {
            hasRunMerge = true;
          } else {
            hasWrap = true;
          }
        }
        if (hasRunMerge) {
          var runBadge = document.createElement("span");
          runBadge.className = "wrap-badge";
          runBadge.textContent = "[split-runs]";
          lineDiv.appendChild(runBadge);
        }
        if (hasWrap) {
          var wrapBadge = document.createElement("span");
          wrapBadge.className = "wrap-badge";
          wrapBadge.textContent = "[wrapped]";
          lineDiv.appendChild(wrapBadge);
        }
      }

      var unitFindings = findingsByUnit[unit.unit_id] || [];
      unitFindings.sort(function (a, b) {
        return a.utf16_start - b.utf16_start;
      });

      var text = unit.text;
      var cursor = 0;
      for (var j = 0; j < unitFindings.length; j += 1) {
        var finding = unitFindings[j];
        var s16 = finding.utf16_start;
        var e16 = finding.utf16_end;
        if (s16 > cursor) {
          lineDiv.appendChild(document.createTextNode(text.slice(cursor, s16)));
        }
        var mark = document.createElement("mark");
        mark.className = finding.is_specific_classification ? "hl-specific" : "hl-ambiguous";
        mark.setAttribute("data-finding-id", finding.finding_id);
        mark.id = "finding-text-" + finding.finding_id;
        mark.setAttribute("tabindex", "-1");
        mark.setAttribute("aria-describedby", "active-finding-status");
        mark.setAttribute("title", finding.finding_id + ": " + finding.classification);
        mark.textContent = text.slice(s16, e16);
        lineDiv.appendChild(mark);
        cursor = e16;
      }
      if (cursor < text.length) {
        lineDiv.appendChild(document.createTextNode(text.slice(cursor)));
      }
      if (isDocx) {
        appendDocxUnit(container, unit, lineDiv, layout);
      } else {
        container.appendChild(lineDiv);
      }
    }
  }

  function renderWarnings(data) {
    var card = el("warnings-card");
    var list = el("warnings-list");
    clearChildren(list);

    if (!data.warnings || data.warnings.length === 0) {
      card.hidden = true;
      return;
    }
    card.hidden = false;
    for (var i = 0; i < data.warnings.length; i += 1) {
      var w = data.warnings[i];
      var li = document.createElement("li");
      li.className = "warning-item " + (w.severity === "BLOCKING" ? "warning-blocking" : "warning-ack");

      var textDiv = document.createElement("div");
      var strong = document.createElement("strong");
      strong.textContent = "[" + w.severity + "] " + w.code + ": ";
      textDiv.appendChild(strong);
      textDiv.appendChild(document.createTextNode(w.message));
      if (w.anchor && w.anchor.page_index !== null && w.anchor.page_index !== undefined) {
        textDiv.appendChild(document.createTextNode(" (Page " + String(w.anchor.page_index + 1) + ")"));
      } else if (w.anchor && w.anchor.container_id) {
        textDiv.appendChild(document.createTextNode(" (" + w.anchor.container_id + ")"));
      }
      li.appendChild(textDiv);

      if (w.severity === "ACKNOWLEDGEABLE") {
        var lbl = document.createElement("label");
        lbl.className = "checkbox-row";
        var cb = document.createElement("input");
        cb.type = "checkbox";
        cb.className = "ack-warning-cb";
        cb.setAttribute("data-warning-code", w.code);
        cb.addEventListener("change", updateConfirmGateState);
        lbl.appendChild(cb);
        lbl.appendChild(document.createTextNode("Acknowledge warning"));
        li.appendChild(lbl);
      }
      list.appendChild(li);
    }
  }

  function updateActiveFinding() {
    var previous = document.querySelectorAll(".finding-active");
    for (var i = 0; i < previous.length; i += 1) {
      previous[i].classList.remove("finding-active");
      var label = previous[i].querySelector(".finding-active-label");
      if (label) { label.hidden = true; }
    }
    if (activeFindingId === null) { return; }
    var mark = el("finding-text-" + activeFindingId);
    var row = el("finding-row-" + activeFindingId);
    if (!mark || !row) { return; }
    mark.classList.add("finding-active");
    row.classList.add("finding-active");
    row.querySelector(".finding-active-label").hidden = false;
    var status = "Active finding " + activeFindingId + (docxWantPages ?
      " — use Show in text to identify the exact passage." : " — identified in extracted text.");
    if (el("active-finding-status").textContent !== status) { setText("active-finding-status", status); }
  }

  function updateJumpPageButtons() {
    var buttons = document.querySelectorAll(".jump-to-page");
    var pages = docxPreviewStatus && docxPreviewStatus.finding_pages;
    for (var i = 0; i < buttons.length; i += 1) {
      var button = buttons[i];
      var page = pages && pages[button.getAttribute("data-finding-id")];
      var reason = docxPreviewLoading ? "Pages loading" :
        (!docxPreviewStatus || docxPreviewStatus.state !== "READY" || !docxPageReady) ? "Pages unavailable" :
        (!Number.isInteger(page) || page < 0 || page >= docxPreviewStatus.page_count) ? "Page not mapped" : "";
      button.disabled = Boolean(reason);
      var note = el(button.getAttribute("aria-describedby"));
      if (note.textContent !== reason) { note.textContent = reason; }
      note.hidden = !reason;
    }
  }

  function jumpFindingToPage(findingId, generation) {
    if (generation !== activeGeneration || !reviewData || docxPreviewLoading || !docxPageReady ||
        !docxPreviewStatus || docxPreviewStatus.state !== "READY") { return; }
    var page = docxPreviewStatus.finding_pages && docxPreviewStatus.finding_pages[findingId];
    if (!Number.isInteger(page) || page < 0 || page >= docxPreviewStatus.page_count ||
        !el("finding-row-" + findingId)) { return; }
    activeFindingId = findingId;
    docxWantPages = true;
    updateDocxView();
    var viewer = el("docx-page-view");
    viewer.scrollTop = 0;
    viewer.focus({ preventScroll: true });
    viewer.scrollIntoView({ block: "start", inline: "nearest", behavior: "instant" });
    if (page !== docxPageIndex) { loadDocxPage(page); }
  }

  function showFindingInText(findingId, generation) {
    if (generation !== activeGeneration || !reviewData) { return; }
    var mark = el("finding-text-" + findingId);
    if (!mark || !el("finding-row-" + findingId)) {
      showInfo("This finding is no longer available. Load the current document review.");
      return;
    }
    activeFindingId = findingId;
    docxWantPages = false;
    updateDocxView();
    mark.focus({ preventScroll: true });
    mark.scrollIntoView({ block: "center", inline: "nearest", behavior: "instant" });
  }

  function closeFindingMenu(restoreFocus) {
    if (!openFindingMenu) { return; }
    var current = openFindingMenu;
    openFindingMenu = null;
    current.menu.hidePopover();
    current.trigger.setAttribute("aria-expanded", "false");
    if (restoreFocus && current.trigger.isConnected) { current.trigger.focus({ preventScroll: true }); }
  }

  function setupFindingMenu(trigger, menu) {
    trigger.setAttribute("popovertarget", menu.id);
    var items = menu.querySelectorAll("button");
    items.forEach(function (item) {
      item.setAttribute("role", "menuitem");
      item.tabIndex = -1;
    });
    function open(last) {
      closeFindingMenu(false);
      menu.showPopover();
      openFindingMenu = { trigger: trigger, menu: menu };
      trigger.setAttribute("aria-expanded", "true");
      var rect = trigger.getBoundingClientRect();
      var width = menu.offsetWidth, height = menu.offsetHeight;
      menu.style.left = Math.max(8, Math.min(rect.right - width, window.innerWidth - width - 8)) + "px";
      menu.style.top = Math.max(8, rect.bottom + height + 4 <= window.innerHeight - 8 ? rect.bottom + 4 : rect.top - height - 4) + "px";
      var enabled = Array.from(items).filter(function (item) { return !item.disabled; });
      enabled[last ? enabled.length - 1 : 0].focus({ preventScroll: true });
    }
    trigger.addEventListener("click", function (event) {
      // Prevent a second native toggle; custom handling owns positioning and focus.
      event.preventDefault();
      if (menu.matches(":popover-open")) { closeFindingMenu(true); } else { open(false); }
    });
    trigger.addEventListener("keydown", function (event) {
      if (event.key === "ArrowDown" || event.key === "ArrowUp") {
        event.preventDefault();
        open(event.key === "ArrowUp");
      }
    });
    menu.addEventListener("beforetoggle", function (event) {
      if (event.newState === "closed") {
        trigger.setAttribute("aria-expanded", "false");
        if (openFindingMenu && openFindingMenu.menu === menu) { openFindingMenu = null; }
      }
    });
    menu.addEventListener("click", function (event) {
      var button = event.target.closest("button");
      if (button && !button.disabled) { closeFindingMenu(true); }
    }, true);
    menu.addEventListener("keydown", function (event) {
      if (event.key === "Escape" || event.key === "Tab") {
        if (event.key === "Escape") { event.preventDefault(); }
        closeFindingMenu(true);
        return;
      }
      if (["ArrowDown", "ArrowUp", "Home", "End"].indexOf(event.key) === -1) { return; }
      event.preventDefault();
      var enabled = Array.from(items).filter(function (item) { return !item.disabled; });
      var index = enabled.indexOf(document.activeElement);
      var next = event.key === "Home" ? 0 : event.key === "End" ? enabled.length - 1 :
        (index + (event.key === "ArrowDown" ? 1 : -1) + enabled.length) % enabled.length;
      enabled[next].focus({ preventScroll: true });
    });
  }

  window.addEventListener("resize", function () { closeFindingMenu(false); });
  window.addEventListener("scroll", function (event) {
    if (openFindingMenu && !openFindingMenu.menu.contains(event.target)) { closeFindingMenu(false); }
  }, true);

  function renderFindingsTable(data) {
    closeFindingMenu(false);
    var unitsById = new Map(data.units.map(function (unit) { return [unit.unit_id, unit]; }));
    var tbody = el("findings-tbody");
    clearChildren(tbody);
    if (!data.findings || data.findings.length === 0) {
      var trEmpty = document.createElement("tr");
      var tdEmpty = document.createElement("td");
      tdEmpty.setAttribute("colspan", "6");
      tdEmpty.className = "muted";
      tdEmpty.textContent = "No supported identifier matches found.";
      trEmpty.appendChild(tdEmpty);
      tbody.appendChild(trEmpty);
      return;
    }

    for (var i = 0; i < data.findings.length; i += 1) {
      var f = data.findings[i];
      var tr = document.createElement("tr");
      tr.id = "finding-row-" + f.finding_id;

      var tdId = document.createElement("td");
      var codeId = document.createElement("code");
      codeId.textContent = f.finding_id;
      tdId.appendChild(codeId);
      var activeLabel = document.createElement("span");
      activeLabel.className = "finding-active-label";
      activeLabel.textContent = " Active";
      activeLabel.hidden = true;
      tdId.appendChild(activeLabel);
      tr.appendChild(tdId);

      var tdSpan = document.createElement("td");
      var anchorInfo = f.unit_id;
      if (f.anchors && f.anchors.length) {
        var firstAnchor = f.anchors[0];
        if (firstAnchor.page_index !== null && firstAnchor.page_index !== undefined) {
          anchorInfo = "page " + String(firstAnchor.page_index + 1) + " (" + String(firstAnchor.precision || "REGION") + ")";
        } else if (firstAnchor.line_index !== null && firstAnchor.line_index !== undefined) {
          anchorInfo = "line " + String(firstAnchor.line_index + 1);
        } else if (firstAnchor.container_id) {
          anchorInfo = firstAnchor.container_id + " (" + String(firstAnchor.precision || "CONTAINER") + ")";
        }
      }
      var matched = document.createElement("code");
      matched.className = "finding-matched-text";
      var unit = unitsById.get(f.unit_id);
      var validSpan = unit && Number.isInteger(f.utf16_start) && Number.isInteger(f.utf16_end) &&
        f.utf16_start >= 0 && f.utf16_end > f.utf16_start && f.utf16_end <= unit.text.length;
      matched.textContent = validSpan ? unit.text.slice(f.utf16_start, f.utf16_end) : "Unavailable";
      var location = document.createElement("div");
      location.className = "finding-location muted";
      location.textContent = anchorInfo + " [" + String(f.start) + ", " + String(f.end) + ")";
      tdSpan.appendChild(matched);
      tdSpan.appendChild(location);
      tr.appendChild(tdSpan);

      var tdTags = document.createElement("td");
      for (var t = 0; t < f.accepting_tags.length; t += 1) {
        var pill = document.createElement("span");
        pill.className = "tag-pill";
        pill.textContent = f.accepting_tags[t];
        tdTags.appendChild(pill);
      }
      tr.appendChild(tdTags);

      var tdClass = document.createElement("td");
      var classStrong = document.createElement("strong");
      classStrong.textContent = f.classification;
      tdClass.appendChild(classStrong);
      tr.appendChild(tdClass);

      var tdEv = document.createElement("td");
      tdEv.textContent = f.evidence_codes.join(", ");
      tr.appendChild(tdEv);

      var tdTrace = document.createElement("td");
      tdTrace.className = "finding-actions-cell";
      var trigger = document.createElement("button");
      trigger.type = "button";
      trigger.className = "finding-menu-trigger";
      trigger.id = "finding-actions-" + f.finding_id;
      trigger.setAttribute("aria-label", "Actions for finding " + f.finding_id);
      trigger.setAttribute("aria-haspopup", "menu");
      trigger.setAttribute("aria-expanded", "false");
      trigger.setAttribute("aria-controls", "finding-menu-" + f.finding_id);
      trigger.innerHTML = '<svg width="18" height="18" viewBox="0 0 18 18" fill="currentColor" aria-hidden="true"><circle cx="9" cy="4" r="1.5"/><circle cx="9" cy="9" r="1.5"/><circle cx="9" cy="14" r="1.5"/></svg>';
      tdTrace.appendChild(trigger);
      var menu = document.createElement("div");
      menu.id = "finding-menu-" + f.finding_id;
      menu.className = "finding-menu";
      menu.setAttribute("popover", "auto");
      menu.setAttribute("role", "menu");
      menu.setAttribute("aria-labelledby", trigger.id);
      if (data.source_format === "pdf" || data.source_format === "docx") {
        var jumpBtn = document.createElement("button");
        jumpBtn.type = "button";
        jumpBtn.className = "jump-to-page";
        jumpBtn.textContent = "Jump to page";
        jumpBtn.setAttribute("data-finding-id", f.finding_id);
        jumpBtn.setAttribute("aria-label", "Jump to original page for finding " + f.finding_id);
        jumpBtn.setAttribute("aria-controls", "docx-page-view");
        jumpBtn.setAttribute("aria-describedby", "jump-page-reason-" + f.finding_id);
        var jumpReason = document.createElement("span");
        jumpReason.id = "jump-page-reason-" + f.finding_id;
        jumpReason.className = "muted";
        (function (findingId, generation) {
          jumpBtn.addEventListener("click", function () { jumpFindingToPage(findingId, generation); });
        })(f.finding_id, activeGeneration);
        menu.appendChild(jumpBtn);
        menu.appendChild(jumpReason);
        menu.appendChild(document.createTextNode(" "));
      }
      var showBtn = document.createElement("button");
      showBtn.type = "button";
      showBtn.className = "show-in-text";
      showBtn.textContent = "Show in text";
      showBtn.setAttribute("aria-label", "Show finding " + f.finding_id + " in text");
      showBtn.setAttribute("aria-controls", "highlighted-preview");
      (function (findingId, generation) {
        showBtn.addEventListener("click", function () {
          showFindingInText(findingId, generation);
        });
      })(f.finding_id, activeGeneration);
      menu.appendChild(showBtn);
      menu.appendChild(document.createTextNode(" "));
      var traceBtn = document.createElement("button");
      traceBtn.type = "button";
      traceBtn.textContent = "Inspect Trace";
      (function (findingId) {
        traceBtn.addEventListener("click", function () {
          inspectFindingTrace(findingId);
        });
      })(f.finding_id);
      menu.appendChild(traceBtn);
      tdTrace.appendChild(menu);
      tr.appendChild(tdTrace);
      setupFindingMenu(trigger, menu);

      tbody.appendChild(tr);
    }
    updateJumpPageButtons();
  }

  function updateConfirmGateState() {
    var hasBlocking = Boolean(reviewData && reviewData.has_blocking_warnings);
    var confirmed = Boolean(reviewData && reviewData.review_confirmed);
    var reviewChecked = el("chk-review-confirmed").checked;
    var ackBoxes = document.querySelectorAll(".ack-warning-cb");
    var allAcked = Array.from(ackBoxes).every(function (box) { return box.checked; });
    el("chk-review-confirmed").disabled = !reviewData || hasBlocking || confirmed || exportPending;
    el("btn-confirm-review").disabled = !reviewData || hasBlocking || confirmed || exportPending || !reviewChecked || !allAcked;
    el("btn-export").disabled = !reviewData || hasBlocking || !confirmed || exportPending;
    document.querySelectorAll('input[name="export-format"]').forEach(function (radio) { radio.disabled = exportPending; });
    var hint;
    if (!reviewData) { hint = "Analyze a document to begin review."; }
    else if (hasBlocking) { hint = "Blocking coverage warnings prevent confirmation and export. They cannot be overridden."; }
    else if (confirmed) { hint = "Review confirmed."; }
    else {
      var missing = [];
      if (!allAcked) { missing.push("Acknowledge the coverage warnings above."); }
      if (!reviewChecked) { missing.push("Review the findings and select the confirmation checkbox."); }
      hint = missing.length ? missing.join(" ") : "Select Confirm review to enable export.";
    }
    setText("review-gate-hint", hint);
    el("review-warnings-link").hidden = !reviewData || (!hasBlocking && (confirmed || allAcked));
    setText("export-gate-hint", hasBlocking ? "Export unavailable: blocking coverage warnings." :
      exportPending ? "Export in progress. Please wait." : confirmed ? "Ready to export." : "Complete review confirmation to export.");
  }

  function showExportError(message) {
    setText("export-status", "");
    setText("export-error", message);
    el("export-error").hidden = false;
  }

  function populateTraceScopeDropdown(data) {
    var sel = el("select-trace-scope");
    clearChildren(sel);
    var docOpt = document.createElement("option");
    docOpt.value = "";
    docOpt.textContent = "Document Trace (Combined Minimized DFA)";
    sel.appendChild(docOpt);

    for (var i = 0; i < data.findings.length; i += 1) {
      var f = data.findings[i];
      var opt = document.createElement("option");
      opt.value = f.finding_id;
      opt.textContent = f.finding_id + " (" + f.classification + ")";
      sel.appendChild(opt);
    }
    sel.disabled = false;
  }

  function loadTrace(findingId) {
    var api = getApi();
    if (!api || !activeGeneration) {
      return Promise.resolve(null);
    }
    var gen = activeGeneration;
    return api.trace(gen, findingId || null).then(function (resp) {
      if (gen !== activeGeneration || !reviewData) { return null; }
      if (!resp || !resp.ok || !resp.data) {
        showError(resp && resp.error ? resp.error.message : "Failed to load runtime trace.");
        return null;
      }
      renderTrace(resp.data);
      return resp.data;
    });
  }

  function inspectFindingTrace(findingId) {
    switchTab("automata");
    selectedPatternId = "COMBINED";
    selectedStage = "minimized_dfa";
    el("select-pattern").value = "COMBINED";
    el("select-stage").value = "minimized_dfa";
    el("select-trace-scope").value = findingId;
    loadAutomatonView("COMBINED", "minimized_dfa").then(function () {
      loadTrace(findingId);
    });
  }

  function renderTrace(tData) {
    stopTracePlayback();
    traceData = tData;
    traceStepIndex = 0;

    setText(
      "trace-counts",
      (tData.truncated ? "Showing " + String(tData.shown_count) + " of " : "") +
        String(tData.total_count) + (tData.total_count === 1 ? " event" : " events")
    );

    var list = el("trace-list");
    clearChildren(list);
    var unitsById = new Map((reviewData ? reviewData.units : []).map(function (unit) { return [unit.unit_id, unit]; }));
    var charactersByUnit = new Map();
    function consumedCharacter(event) {
      // Buffer flush/mask/accept/reprocess events do not consume a new input character.
      var consumes = event.action === "HOLD" ||
        (event.action === "FLUSH_LITERAL" && event.controller_state_before === "q0" && event.symbol_class_id !== null);
      if (!consumes) { return "—"; }
      var unit = unitsById.get(event.unit_id);
      if (!unit || !Number.isInteger(event.position) || event.position < 0) { return "Unavailable"; }
      if (!charactersByUnit.has(unit.unit_id)) { charactersByUnit.set(unit.unit_id, Array.from(unit.text)); }
      var character = charactersByUnit.get(unit.unit_id)[event.position];
      if (character === undefined) { return "Unavailable"; }
      var whitespace = { " ": "Space", "\t": "Tab", "\n": "Line break", "\r": "Carriage return", "\u00a0": "NBSP" };
      return whitespace[character] || character;
    }
    var actions = { HOLD: "Hold", REMEMBER_ACCEPT: "Remember acceptance", FLUSH_LITERAL: "Output literal",
      EMIT_MASK: "Mask match", REPROCESS_SUFFIX: "Reprocess suffix" };
    for (var i = 0; i < tData.events.length; i += 1) {
      var ev = tData.events[i];
      var li = document.createElement("li");
      var row = document.createElement("button");
      row.type = "button";
      row.className = "trace-event-row";
      var number = document.createElement("span");
      number.className = "trace-event-number";
      number.textContent = String(i + 1);
      var description = document.createElement("span");
      description.className = "trace-event-action";
      description.textContent = (actions[ev.action] || ev.action) + (ev.finding_id ? " (" + ev.finding_id + ")" : "");
      var consumed = document.createElement("code");
      consumed.className = "trace-consumed-character";
      consumed.textContent = consumedCharacter(ev);
      consumed.setAttribute("aria-label", consumed.textContent === "—" ? "No new input consumed" : "Input: " + consumed.textContent);
      row.appendChild(number);
      row.appendChild(consumed);
      row.appendChild(description);
      li.appendChild(row);
      (function (idx) {
        li.addEventListener("click", function () {
          renderTraceStep(idx);
        });
      })(i);
      list.appendChild(li);
    }

    window.__PRIVATAPH_STATE__.traceTotal = tData.events.length;
    window.__PRIVATAPH_STATE__.traceFindingId = tData.finding_id;
    window.__PRIVATAPH_STATE__.traceReady = true;
    if (tData.events.length > 0) {
      renderTraceStep(0);
    } else {
      clearTraceDetails();
      if (cyInstance) { cyInstance.elements().removeClass("active-node active-edge"); }
      updateTraceStateDimming();
      updateGraphControls();
      el("btn-trace-prev").disabled = true;
      el("btn-trace-play").disabled = true;
      el("btn-trace-next").disabled = true;
      el("btn-trace-reset").disabled = true;
    }
    updateTraceMismatchBanner();
  }

  function updateTraceMismatchBanner() {
    var notice = el("trace-mismatch-notice");
    if (!traceData || !automatonData) {
      notice.hidden = true;
      return;
    }
    var matchesMachine =
      automatonData.machine_id === traceData.machine_id &&
      automatonData.stage === traceData.stage;
    if (matchesMachine) {
      notice.hidden = true;
      notice.textContent = "";
    } else {
      notice.textContent =
        "Note: Runtime trace belongs to " + traceData.machine_id + " (" + traceData.stage + "). " +
        "Currently displayed graph is " + automatonData.machine_id + " (" + automatonData.stage + "), so graph state highlighting is paused to avoid relabeling states.";
      notice.hidden = false;
    }
  }

  function updateTraceStateDimming() {
    if (!cyInstance) { return; }
    var nodes = cyInstance.nodes();
    nodes.removeClass("trace-dimmed-state");
    if (!el("chk-trace-dim-states").checked || !traceData || !automatonData ||
        automatonData.machine_id !== traceData.machine_id || automatonData.stage !== traceData.stage) { return; }
    var event = traceData.events[traceStepIndex];
    if (!event) { return; }
    nodes.filter(function (node) {
      return node.id() !== "s" + String(event.from_state) && node.id() !== "s" + String(event.to_state);
    }).addClass("trace-dimmed-state");
  }

  function clearTraceDetails() {
    ["trace-ctrl", "trace-buf-len", "trace-transition", "trace-symbol", "trace-tags", "trace-location"].forEach(function (id) {
      setText(id, "—");
    });
  }

  function renderTraceStep(index) {
    if (!traceData || !traceData.events.length) {
      return;
    }
    var events = traceData.events;
    var clamped = Math.max(0, Math.min(index, events.length - 1));
    traceStepIndex = clamped;
    var ev = events[clamped];

    setText("trace-ctrl", ev.controller_state_before + " → " + ev.controller_state_after);
    setText("trace-buf-len", String(ev.buffer_length));
    setText("trace-transition", "s" + String(ev.from_state) + " → s" + String(ev.to_state));
    setText("trace-symbol", ev.symbol_class_label);
    setText("trace-tags", ev.accepting_tags.length ? ev.accepting_tags.join(", ") : "None");
    setText("trace-location", ev.unit_id + " · offset " + String(ev.position));

    if (cyInstance && automatonData && automatonData.machine_id === traceData.machine_id && automatonData.stage === traceData.stage) {
      cyInstance.elements().removeClass("active-node active-edge");
      cyInstance.getElementById("s" + String(ev.to_state)).addClass("active-node");
      if (ev.edge_id) {
        cyInstance.getElementById(ev.edge_id).addClass("active-edge");
      }
    }
    updateTraceStateDimming();
    updateGraphControls();

    var items = el("trace-list").children;
    for (var i = 0; i < items.length; i += 1) {
      items[i].classList.toggle("active-step", i === clamped);
      var button = items[i].querySelector("button");
      if (i === clamped) { button.setAttribute("aria-current", "step"); }
      else { button.removeAttribute("aria-current"); }
    }
    var scroller = el("trace-list-scroll");
    var bounds = scroller.getBoundingClientRect();
    var selectedBounds = items[clamped].getBoundingClientRect();
    var top = bounds.top + scroller.querySelector(".trace-list-heading").offsetHeight;
    if (selectedBounds.top < top) { scroller.scrollTop -= top - selectedBounds.top; }
    else if (selectedBounds.bottom > bounds.bottom) { scroller.scrollTop += selectedBounds.bottom - bounds.bottom; }

    el("btn-trace-prev").disabled = clamped === 0;
    el("btn-trace-next").disabled = clamped >= events.length - 1;
    el("btn-trace-play").disabled = events.length <= 1;
    el("btn-trace-reset").disabled = false;
    window.__PRIVATAPH_STATE__.traceIndex = clamped;
  }

  function loadAutomatonView(patternId, stage) {
    var api = getApi();
    if (!api) {
      return Promise.resolve(null);
    }
    return api.automaton_view(patternId, stage).then(function (resp) {
      if (!resp || !resp.ok || !resp.data) {
        showError(resp && resp.error ? resp.error.message : "Unable to load automaton view.");
        return null;
      }
      renderAutomatonView(resp.data);
      return resp.data;
    });
  }

  var automatonStages = {
    epsilon_nfa: { label: "Thompson ε-NFA", explanation: "Patterns are assembled into machines with ε-transitions, which consume no input." },
    dfa: { label: "Determinized DFA", explanation: "Each input symbol leads to at most one next state; ε-transitions have been removed." },
    completed_dfa: { label: "Completed DFA", explanation: "Missing transitions lead to a dead state, making the DFA complete." },
    minimized_dfa: { label: "Minimized DFA", explanation: "Minimization merges equivalent states while preserving accepting tags and recognized formats." }
  };

  function renderAutomatonReference(data) {
    var summary = data.pipeline_summary;
    var stage = automatonStages[data.stage];
    setText("stage-explanation", stage.label + ": " + stage.explanation);
    var definitions = el("pattern-definitions-body");
    clearChildren(definitions);
    data.variants.forEach(function (variant) {
      var row = document.createElement("tr");
      var name = document.createElement("th");
      name.scope = "row";
      name.textContent = variant.id;
      var expression = document.createElement("td");
      var code = document.createElement("code");
      code.textContent = variant.expression;
      expression.appendChild(code);
      row.appendChild(name);
      row.appendChild(expression);
      definitions.appendChild(row);
    });
    setText("pattern-max-length", "Maximum match length: " + String(summary.max_display_length) + " characters.");
    setText("pattern-context-labels", data.pattern_id === "COMBINED" ?
      "Select an identifier family to inspect its context labels." :
      "Context labels: " + (data.context_labels.length ? data.context_labels.join(", ") : "None") + ".");
    var statistics = el("construction-statistics-body");
    clearChildren(statistics);
    summary.stages.forEach(function (item) {
      var row = document.createElement("tr");
      var name = document.createElement("th");
      name.scope = "row";
      name.textContent = automatonStages[item.stage].label;
      if (item.stage === data.stage) {
        row.setAttribute("aria-current", "true");
        name.appendChild(document.createTextNode(" — Selected"));
      }
      row.appendChild(name);
      [item.state_count, item.transition_count].forEach(function (count) {
        var cell = document.createElement("td");
        cell.textContent = String(count);
        row.appendChild(cell);
      });
      statistics.appendChild(row);
    });
    var reduction = summary.minimization_reduction;
    setText("minimization-summary", "Minimization removed " + String(reduction.states_removed) +
      " states in " + String(reduction.refinement_passes) + " refinement passes.");
  }

  function renderAutomatonView(data) {
    automatonData = data;
    clearChildren(el("select-graph-state"));
    var statePlaceholder = document.createElement("option");
    statePlaceholder.value = "";
    statePlaceholder.textContent = "Choose a state";
    el("select-graph-state").appendChild(statePlaceholder);
    setText("graph-state-details", "");
    el("graph-state-details").hidden = true;
    el("cy").removeAttribute("title");
    var view = data.view;

    setText("graph-title", data.pattern_id.replace(/_/g, " ") + " - " + automatonStages[data.stage].label);
    setText(
      "graph-counts",
      String(view.shown_node_count) + "/" + String(view.total_node_count) +
        " nodes, " + String(view.shown_edge_count) + "/" + String(view.total_edge_count) + " edges"
    );

    renderAutomatonReference(data);

    var suppressedNotice = el("graph-suppressed-notice");
    var cyContainer = el("cy");
    if (view.diagram_suppressed) {
      if (cyInstance) {
        cyInstance.destroy();
        cyInstance = null;
      }
      cyContainer.style.display = "none";
      suppressedNotice.textContent =
        "Diagram suppressed above display cap (" + String(view.total_node_count) + " states, " +
        String(view.total_edge_count) + " edges). Inspect the bounded transition table below.";
      suppressedNotice.hidden = false;
      window.__PRIVATAPH_STATE__.nodeCount = 0;
      window.__PRIVATAPH_STATE__.edgeCount = 0;
      graphNeedsFit = false;
    } else {
      suppressedNotice.hidden = true;
      cyContainer.style.display = "block";
      var elements = [];
      for (var n = 0; n < view.nodes.length; n += 1) {
        var node = view.nodes[n];
        var role = "internal";
        if (node.is_dead) {
          role = "dead";
        } else if (node.is_accepting) {
          role = "accepting";
        } else if (node.is_start) {
          role = "start";
        }
        var label = "s" + String(node.state_id);
        var details = label;
        if (node.is_start) {
          details += " (start)";
        }
        if (node.is_dead) {
          details += " (dead)";
        }
        if (node.accepting_tags.length) {
          details += " — Accepting formats: " + node.accepting_tags.join(", ");
        }
        var stateOption = document.createElement("option");
        stateOption.value = node.id;
        stateOption.textContent = label;
        el("select-graph-state").appendChild(stateOption);
        elements.push({
          data: {
            id: node.id,
            label: label,
            details: details,
            role: role
          }
        });
      }
      for (var e = 0; e < view.edges.length; e += 1) {
        var edge = view.edges[e];
        elements.push({
          data: {
            id: edge.id,
            source: edge.source,
            target: edge.target,
            label: edge.label
          }
        });
      }
      if (cyInstance) {
        cyInstance.destroy();
      }
      cyInstance = window.cytoscape({
        container: cyContainer,
        elements: elements,
        userPanningEnabled: true,
        userZoomingEnabled: true,
        minZoom: 0.01,
        maxZoom: 4,
        autoungrabify: false,
        style: [
          {
            selector: "node, edge",
            style: { "font-family": 'Allo, "Segoe UI", "Segoe UI Symbol", sans-serif' }
          },
          {
            selector: "node",
            style: {
              "background-color": "#ffffff",
              "border-color": "#0969da",
              "border-width": 2,
              "label": "data(label)",
              "color": "#1f2328",
              "font-size": 12,
              "text-valign": "center",
              "text-halign": "center",
              "width": 32,
              "height": 32
            }
          },
          {
            selector: 'node[role = "start"]',
            style: { "border-width": 3, "shape": "round-rectangle" }
          },
          {
            selector: 'node[role = "accepting"]',
            style: {
              "border-color": "#1a7f37",
              "border-style": "double",
              "border-width": 4,
              "background-color": "#dafbe1"
            }
          },
          {
            selector: 'node[role = "dead"]',
            style: {
              "border-color": "#6e7781",
              "border-style": "dashed",
              "background-color": "#f6f8fa"
            }
          },
          {
            selector: "edge",
            style: {
              "width": 1.5,
              "line-color": "#8c959f",
              "line-opacity": 0,
              "target-arrow-color": "#8c959f",
              "target-arrow-shape": "triangle",
              "curve-style": "bezier",
              "label": "data(label)",
              "font-size": 11,
              "text-background-color": "#ffffff",
              "text-opacity": 0,
              "text-background-opacity": 0,
              "text-background-padding": "1px"
            }
          },
          {
            selector: "edge.incoming-edge",
            style: { "line-color": "#0969da", "target-arrow-color": "#0969da" }
          },
          {
            selector: "edge.outgoing-edge",
            style: { "line-color": "#8250df", "target-arrow-color": "#8250df", "line-style": "dashed" }
          },
          {
            selector: "edge.loop-edge",
            style: { "line-color": "#16767d", "target-arrow-color": "#16767d", "line-style": "dotted" }
          },
          {
            selector: "node.trace-dimmed-state",
            style: { "opacity": 0.08 }
          },
          {
            selector: "node.active-node",
            style: {
              "background-color": "#fff8c5",
              "border-color": "#bf8700",
              "border-width": 4
            }
          },
          {
            selector: "edge.active-edge",
            style: {
              "line-color": "#bf8700",
              "target-arrow-color": "#bf8700",
              "width": 3
            }
          }
        ],
        layout: {
          name: "breadthfirst",
          directed: true,
          padding: 18,
          avoidOverlap: true,
          nodeDimensionsIncludeLabels: false,
          spacingFactor: 1.2
        }
      });
      cyInstance.nodes().forEach(function (node) {
        node.scratch("baseGraphPosition", { x: node.position("x"), y: node.position("y"), height: node.outerHeight() });
      });
      applyGraphSizes();
      applyGraphStateGap();
      cyInstance.on("grab", "node", function (event) {
        stopTracePlayback();
        var node = event.target;
        node.scratch("dragStartPosition", { x: node.position("x"), y: node.position("y") });
      });
      cyInstance.on("free", "node", function (event) {
        var node = event.target;
        var position = node.scratch("dragStartPosition");
        if (position) {
          node.position(position);
          node.removeScratch("dragStartPosition");
        }
      });
      cyInstance.on("zoom", updateGraphZoomControls);
      cyInstance.on("mouseover", "node", function (event) {
        cyContainer.title = event.target.data("details");
        showGraphStateDetails(event.target.id());
      });
      cyInstance.on("mouseout", "node", function () {
        cyContainer.removeAttribute("title");
        showGraphStateDetails(el("select-graph-state").value);
      });
      cyInstance.on("tap", function (event) {
        if (event.target === cyInstance || event.target.isNode()) {
          cyContainer.focus({ preventScroll: true });
          selectGraphState(event.target === cyInstance ? "" : event.target.id());
        }
      });
      var bb = cyInstance.elements().boundingBox();
      window.__PRIVATAPH_STATE__.nodeCount = cyInstance.nodes().length;
      window.__PRIVATAPH_STATE__.edgeCount = cyInstance.edges().length;
      window.__PRIVATAPH_STATE__.bbox = { w: Math.round(bb.w), h: Math.round(bb.h) };
      // Graphs created in the hidden tab need their first fit after becoming visible.
      graphNeedsFit = true;
      if (!el("panel-automata").hidden) { fitGraphView(); }
    }
    updateGraphControls();

    var ttable = view.transition_table;
    setText(
      "table-counts",
      "Showing " + String(ttable.shown_count) + " of " + String(ttable.total_count) + " rows" +
        (ttable.truncated ? " (maximum " + String(ttable.shown_count) + " displayed)." : ".")
    );
    var tbody = el("transition-tbody");
    clearChildren(tbody);
    for (var r = 0; r < ttable.rows.length; r += 1) {
      var row = ttable.rows[r];
      var tr = document.createElement("tr");
      var tdFrom = document.createElement("td");
      tdFrom.textContent = "s" + String(row.source_state);
      var tdSym = document.createElement("td");
      tdSym.textContent = row.symbol_label;
      var tdTo = document.createElement("td");
      tdTo.textContent = "s" + String(row.target_state);
      var tdTags = document.createElement("td");
      tdTags.textContent = row.target_accepting_tags.length ? row.target_accepting_tags.join(", ") : "-";
      tr.appendChild(tdFrom);
      tr.appendChild(tdSym);
      tr.appendChild(tdTo);
      tr.appendChild(tdTags);
      tbody.appendChild(tr);
    }

    updateTraceMismatchBanner();
    if (traceData && traceData.events.length) {
      renderTraceStep(traceStepIndex);
    }
  }

  function loadReadyReview(gen) {
    var api = getApi();
    return api.review(gen).then(function (resp) {
      if (gen !== activeGeneration) { return; }
      if (!resp || !resp.ok || !resp.data) {
        showError(resp && resp.error ? resp.error.message : "Failed to load document review.");
        return;
      }
      var data = resp.data;
      reviewData = data;
      window.__PRIVATAPH_STATE__.reviewLoaded = true;
      window.__PRIVATAPH_STATE__.findingCount = data.findings.length;

      var sourceMetaText = String(data.summary.unit_count) + " unit(s)";
      if (data.source_format === "pdf") {
        sourceMetaText =
          String(data.summary.page_count || 0) + " page(s), " +
          String(data.summary.unit_count) + " unit(s), " +
          String(data.summary.soft_join_count || 0) + " visual wrap(s)";
      } else if (data.source_format === "docx") {
        sourceMetaText =
          String(data.summary.unit_count) + " unit(s), " +
          String(data.summary.table_cell_count || 0) + " table cell(s), " +
          String(data.summary.relationship_count || 0) + " adjacent-label link(s)";
      }
      setText("review-source-meta", sourceMetaText);
      setText(
        "review-counts",
        String(data.summary.finding_count) + " findings (" +
          String(data.summary.overlapping_count) + " overlapping, " +
          String(data.summary.context_required_count) + " context-required)"
      );
      renderSanitizedPreview(data);
      renderHighlightedPreview(data);
      setupDocxPreview(data, gen);
      renderWarnings(data);
      renderFindingsTable(data);
      updateActiveFinding();
      populateTraceScopeDropdown(data);

      el("btn-cancel-op").disabled = true;
      el("btn-close-doc").disabled = false;
      updateConfirmGateState();
      loadTrace(null);
    });
  }

  function startStatusPolling(gen) {
    stopPolling();
    var version = pollVersion;
    var api = getApi();
    function pollOnce() {
      api.operation_status(gen).then(function (resp) {
        if (version !== pollVersion || gen !== activeGeneration) { return; }
        if (!resp || !resp.ok || !resp.data) {
          stopPolling();
          if (resp && resp.error) {
            showError(resp.error.message);
          }
          return;
        }
        var st = resp.data;
        if (st.generation !== activeGeneration) {
          stopPolling();
          return;
        }
        setStatusBadge(st.state);
        showPreviewCleanupError(st.preview_cleanup_error);
        setText(
          "op-progress-text",
          (st.state === "BUSY" || st.state === "CANCELLING") ? "Stage: " + st.stage : ""
        );
        if (st.state === "READY") {
          stopPolling();
          if (exportPending) {
            exportPending = false;
            el("btn-cancel-op").disabled = true;
            updateConfirmGateState();
            if (st.error) {
              showExportError(st.error.message);
            } else if (st.receipt) {
              showExportReceipt(st.receipt);
            }
          } else {
            loadReadyReview(gen);
          }
        } else if (st.state === "FAILED") {
          stopPolling();
          el("btn-cancel-op").disabled = true;
          el("btn-close-doc").disabled = false;
          showError(st.error ? st.error.message : "Operation failed.");
        } else if (st.state === "IDLE") {
          stopPolling();
          clearDocumentUiState();
          setStatusBadge("IDLE");
          if (st.stage === "CANCELLED") {
            showInfo("Operation cancelled and prior session state cleared.");
          }
        }
      });
    }
    pollOnce();
    pollTimer = window.setInterval(pollOnce, 250);
  }

  function handleSubmissionResponse(resp) {
    if (!resp) {
      showError("No response from Python bridge.");
      return false;
    }
    if (!resp.ok) {
      showError(resp.error ? resp.error.message : "Submission failed.");
      return false;
    }
    if (resp.data && resp.data.cancelled) {
      return false;
    }
    hideError();
    hideInfo();
    clearDocumentUiState();
    activeGeneration = resp.generation;
    showPreviewCleanupError(resp.data.preview_cleanup_error);
    window.__PRIVATAPH_STATE__.generation = activeGeneration;
    setStatusBadge(resp.data.state);
    el("btn-cancel-op").disabled = false;
    el("btn-close-doc").disabled = false;
    startStatusPolling(activeGeneration);
    return true;
  }

  function initUI() {
    var api = getApi();
    window.__PRIVATAPH_STATE__.apiKeys = api ? Object.keys(api).sort() : [];
    window.__PRIVATAPH_STATE__.externalAssetCount = countExternalAssets();
    window.__PRIVATAPH_STATE__.storageStatus = inspectStorageStatus();

    if (!api) {
      showError("Python bridge is unavailable.");
      return;
    }

    api.catalog_summary().then(function (resp) {
      if (!resp || !resp.ok || !resp.data) {
        showError("Failed to load pattern catalog summary.");
        return;
      }
      catalogSummaryData = resp.data;
      setText("privacy-notice-text", resp.data.privacy_notice);
      setText("privacy-supporting-text", resp.data.privacy_supporting_sentence);
      if (resp.data.limits) {
        var lim = resp.data.limits;
        var mib = Math.round((lim.max_source_bytes || 0) / (1024 * 1024));
        var modeLabel = lim.is_measured ? "Measured" : "Provisional";
        setText(
          "limits-hint",
          modeLabel + " limits: " + String(mib) + " MiB file, " +
          Number(lim.max_paste_chars).toLocaleString() + " chars, " +
          Number(lim.max_units).toLocaleString() + " units, " +
          String(lim.max_pdf_pages) + " PDF pages, " +
          Number(lim.max_findings).toLocaleString() + " findings."
        );
      }

      var patSelect = el("select-pattern");
      clearChildren(patSelect);
      for (var i = 0; i < resp.data.patterns.length; i += 1) {
        var pat = resp.data.patterns[i];
        var opt = document.createElement("option");
        opt.value = pat.id;
        opt.textContent = pat.id + " (priority " + String(pat.priority) + ")";
        patSelect.appendChild(opt);
      }
      var combOpt = document.createElement("option");
      combOpt.value = "COMBINED";
      combOpt.textContent = "All supported identifiers";
      patSelect.appendChild(combOpt);
      patSelect.value = selectedPatternId;

      return loadAutomatonView(selectedPatternId, selectedStage);
    }).then(function () {
      window.__PRIVATAPH_STATE__.ready = true;
    }).catch(function () {
      showError("Failed to initialize PrivataPH interface.");
    });
  }

  // Event wiring
  el("btn-docx-pages").addEventListener("click", function () {
    if (!docxPreviewGeneration) { return; }
    docxWantPages = true;
    if (docxPreviewStatus && docxPreviewStatus.state === "READY") {
      if (!docxPageReady && !docxPageLoading) { loadDocxPage(docxPageIndex); }
    } else if (!docxPreviewStatus || docxPreviewStatus.state !== "BUSY") {
      pollDocxPreview(docxPreviewGeneration, true);
    }
    updateDocxView();
  });
  el("btn-docx-text").addEventListener("click", function () { docxWantPages = false; updateDocxView(); });
  el("btn-docx-prev").addEventListener("click", function () { loadDocxPage(docxPageIndex - 1); });
  el("btn-docx-next").addEventListener("click", function () { loadDocxPage(docxPageIndex + 1); });
  el("tab-btn-review").addEventListener("click", function () { switchTab("review"); });
  el("tab-btn-automata").addEventListener("click", function () { switchTab("automata"); });

  el("workspace-tabs").addEventListener("keydown", function (event) {
    if (["ArrowLeft", "ArrowRight", "Home", "End"].indexOf(event.key) === -1) { return; }
    event.preventDefault();
    var review = event.key === "Home" || (event.key !== "End" && el("tab-btn-review").getAttribute("aria-selected") !== "true");
    switchTab(review ? "review" : "automata");
    el(review ? "tab-btn-review" : "tab-btn-automata").focus();
  });
  document.querySelectorAll('input[name="input-format"], input[name="input-method"]').forEach(function (radio) {
    radio.addEventListener("change", updateInputLayout);
  });

  el("btn-analyze-paste").addEventListener("click", function () {
    var api = getApi();
    if (!api) { return; }
    api.submit_text(el("paste-input").value).then(handleSubmissionResponse);
  });

  el("btn-clear-paste").addEventListener("click", function () {
    el("paste-input").value = "";
  });

  el("btn-open-file").addEventListener("click", function () {
    var api = getApi();
    if (!api) { return; }
    api.open_file("txt").then(handleSubmissionResponse);
  });

  el("btn-open-pdf").addEventListener("click", function () {
    var api = getApi();
    if (!api) { return; }
    api.open_file("pdf").then(handleSubmissionResponse);
  });

  el("btn-open-docx").addEventListener("click", function () {
    var api = getApi();
    if (!api) { return; }
    api.open_file("docx").then(handleSubmissionResponse);
  });

  el("btn-cancel-op").addEventListener("click", function () {
    var api = getApi();
    if (!api || !activeGeneration) { return; }
    api.cancel(activeGeneration).then(function (resp) {
      if (!resp || !resp.ok || !resp.data) {
        showError(resp && resp.error ? resp.error.message : "Unable to cancel operation.");
        return;
      }
      if (resp.generation) {
        activeGeneration = resp.generation;
        window.__PRIVATAPH_STATE__.generation = activeGeneration;
      }
      clearDocumentUiState();
      showPreviewCleanupError(resp.data.preview_cleanup_error);
      if (resp.data.state === "CANCELLING") {
        setStatusBadge("CANCELLING");
        setText("op-progress-text", "Stage: cancelling (waiting for worker cleanup)...");
        showInfo("Cancellation pending — waiting for worker cleanup…");
        startStatusPolling(activeGeneration);
      } else {
        setStatusBadge("IDLE");
        showInfo("Operation cancelled and prior session state cleared.");
      }
    });
  });

  el("btn-close-doc").addEventListener("click", function () {
    var api = getApi();
    if (!api || !activeGeneration) { return; }
    api.close_document(activeGeneration).then(function (resp) {
      if (!resp || !resp.ok) {
        showError(resp && resp.error ? resp.error.message : "Unable to close document.");
        return;
      }
      if (resp && resp.ok && resp.generation) {
        activeGeneration = resp.generation;
        window.__PRIVATAPH_STATE__.generation = activeGeneration;
      }
      el("paste-input").value = "";
      clearDocumentUiState();
      setStatusBadge(resp.data.state);
      hideError();
      showPreviewCleanupError(resp.data.preview_cleanup_error);
      if (resp.data.state === "CANCELLING") {
        showInfo("Document closed; waiting for worker cleanup…");
        startStatusPolling(activeGeneration);
      } else {
        showInfo("Document closed and session memory cleared.");
      }
    });
  });

  el("chk-review-confirmed").addEventListener("change", updateConfirmGateState);

  el("btn-confirm-review").addEventListener("click", function () {
    var api = getApi();
    if (!api || !activeGeneration) { return; }
    var ackCodes = [];
    var cbs = document.querySelectorAll(".ack-warning-cb");
    for (var i = 0; i < cbs.length; i += 1) {
      if (cbs[i].checked) {
        ackCodes.push(cbs[i].getAttribute("data-warning-code"));
      }
    }
    var gen = activeGeneration;
    el("review-error").hidden = true;
    api.confirm_review(gen, ackCodes).then(function (resp) {
      if (gen !== activeGeneration || !reviewData) { return; }
      if (!resp || !resp.ok) {
        setText("review-error", resp && resp.error ? resp.error.message : "Review confirmation failed.");
        el("review-error").hidden = false;
        return;
      }
      hideError();
      reviewData.review_confirmed = true;
      updateConfirmGateState();
    }).catch(function () {
      if (gen !== activeGeneration || !reviewData) { return; }
      setText("review-error", "Review confirmation could not be completed. Try again.");
      el("review-error").hidden = false;
    });
  });

  function handleExportFormat(fmt) {
    var api = getApi();
    if (!api || !activeGeneration || exportPending) { return; }
    var gen = activeGeneration;
    exportPending = true;
    el("export-error").hidden = true;
    setText("export-error", "");
    setText("export-status", "Preparing export…");
    updateConfirmGateState();
    el("export-receipt-box").hidden = true;
    api.export(gen, fmt).then(function (resp) {
      if (gen !== activeGeneration) { return; }
      if (!resp || !resp.ok) {
        exportPending = false;
        updateConfirmGateState();
        showExportError(resp && resp.error ? resp.error.message : "Export failed.");
        return;
      }
      if (resp.data && resp.data.cancelled) {
        exportPending = false;
        updateConfirmGateState();
        setText("export-status", "Export cancelled. You can choose a format and try again.");
        return;
      }
      hideError();
      hideInfo();
      setStatusBadge(resp.data.state);
      el("btn-cancel-op").disabled = false;
      setText("op-progress-text", "Stage: " + resp.data.stage);
      startStatusPolling(gen);
    }).catch(function () {
      if (gen !== activeGeneration) { return; }
      exportPending = false;
      updateConfirmGateState();
      showExportError("Export could not be completed. Try again.");
    });
  }

  function showExportReceipt(r) {
    setText("export-status", "");
    var box = el("export-receipt-box");
    box.textContent =
      "Export " + r.status + " (" + r.output_format.toUpperCase() + "): " +
      String(r.output_size_bytes) + " bytes, " +
      String(r.redaction_count) + " redactions applied, catalog " +
      r.catalog_version + " (" + r.catalog_hash.slice(0, 12) + "…).";
    box.hidden = false;
  }

  el("review-warnings-link").addEventListener("click", function (event) {
    event.preventDefault();
    el("warnings-card").focus({ preventScroll: true });
    el("warnings-card").scrollIntoView({ block: "start", behavior: "instant" });
  });

  el("btn-export").addEventListener("click", function () {
    handleExportFormat(document.querySelector('input[name="export-format"]:checked').value);
  });

  el("select-pattern").addEventListener("change", function () {
    selectedPatternId = el("select-pattern").value;
    loadAutomatonView(selectedPatternId, selectedStage);
  });

  el("range-arrow-opacity").addEventListener("input", updateGraphControls);
  el("range-arrow-label-opacity").addEventListener("input", updateGraphControls);
  el("range-state-gap").addEventListener("input", function () {
    setText("state-gap-value", this.value + " px");
  });
  el("range-state-gap").addEventListener("change", function () {
    stopTracePlayback();
    applyGraphStateGap();
  });
  el("range-state-spacing").addEventListener("input", function () {
    setText("state-spacing-value", this.value + "%");
  });
  ["range-state-spacing", "range-state-size"].forEach(function (id) {
    el(id).addEventListener("change", function () {
      stopTracePlayback();
      applyGraphStateGap();
    });
  });
  ["range-state-size", "range-state-name-size", "range-transition-label-size"].forEach(function (id) {
    el(id).addEventListener("input", applyGraphSizes);
  });
  el("btn-graph-fit").addEventListener("click", fitGraphView);
  el("btn-graph-zoom-in").addEventListener("click", function () { zoomGraph(1.25); });
  el("btn-graph-zoom-out").addEventListener("click", function () { zoomGraph(1 / 1.25); });
  el("select-graph-state").addEventListener("change", function () {
    selectGraphState(this.value);
  });
  el("automaton-graph-card").addEventListener("keydown", function (event) {
    if (event.key === "Escape") { selectGraphState(""); }
  });

  el("select-stage").addEventListener("change", function () {
    selectedStage = el("select-stage").value;
    loadAutomatonView(selectedPatternId, selectedStage);
  });

  el("select-trace-scope").addEventListener("change", function () {
    var fid = el("select-trace-scope").value;
    loadTrace(fid || null);
  });

  el("chk-trace-dim-states").addEventListener("change", updateTraceStateDimming);

  el("btn-trace-prev").addEventListener("click", function () {
    stopTracePlayback();
    renderTraceStep(traceStepIndex - 1);
  });

  el("btn-trace-next").addEventListener("click", function () {
    stopTracePlayback();
    renderTraceStep(traceStepIndex + 1);
  });

  el("btn-trace-reset").addEventListener("click", function () {
    stopTracePlayback();
    renderTraceStep(0);
  });

  el("btn-trace-play").addEventListener("click", function () {
    if (!traceData || traceData.events.length <= 1) { return; }
    if (playTimer !== null) {
      stopTracePlayback();
      return;
    }
    if (traceStepIndex >= traceData.events.length - 1) {
      renderTraceStep(0);
    }
    el("btn-trace-play").textContent = "Pause";
    playTimer = window.setInterval(function () {
      if (!traceData || traceStepIndex >= traceData.events.length - 1) {
        stopTracePlayback();
        return;
      }
      renderTraceStep(traceStepIndex + 1);
    }, 350);
  });

  // Self-test hooks (no document data persisted)
  window.__privataphSubmitForTest = function (text) {
    el("paste-input").value = text;
    var api = getApi();
    if (!api) { return false; }
    api.submit_text(text).then(handleSubmissionResponse);
    return true;
  };

  window.__privataphInspectHighlightForTest = function (unitIdx) {
    var lines = el("highlighted-preview").querySelectorAll(".preview-line");
    if (unitIdx < 0 || unitIdx >= lines.length) {
      return null;
    }
    var mark = lines[unitIdx].querySelector("mark");
    return {
      lineText: lines[unitIdx].textContent,
      markedText: mark ? mark.textContent : null
    };
  };

  window.__privataphInspectTraceForTest = function (findingId) {
    var api = getApi();
    if (!api || !activeGeneration) { return false; }
    window.__PRIVATAPH_STATE__.traceReady = false;
    inspectFindingTrace(findingId);
    return true;
  };

  window.__privataphNextTraceStep = function () {
    renderTraceStep(traceStepIndex + 1);
    return window.__PRIVATAPH_STATE__.traceIndex;
  };

  window.__privataphResetTraceStep = function () {
    renderTraceStep(0);
    return window.__PRIVATAPH_STATE__.traceIndex;
  };

  window.__privataphCloseForTest = function () {
    el("paste-input").value = "";
    clearDocumentUiState();
    return true;
  };

  window.__privataphInspectDomWipeForTest = function () {
    return {
      pasteValue: el("paste-input").value,
      highlightedText: el("highlighted-preview").textContent,
      sanitizedText: el("sanitized-preview").textContent,
      findingsText: el("findings-tbody").textContent
    };
  };

  window.addEventListener("pagehide", function () {
    el("paste-input").value = "";
    clearDocumentUiState();
    if (cyInstance) {
      cyInstance.destroy();
      cyInstance = null;
    }
  });

  window.addEventListener("beforeunload", function () {
    el("paste-input").value = "";
    clearDocumentUiState();
    if (cyInstance) {
      cyInstance.destroy();
      cyInstance = null;
    }
  });

  window.addEventListener("pywebviewready", initUI);
})();
