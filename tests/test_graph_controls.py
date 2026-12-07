"""Exercise graph presentation in WebView2 without capturing screenshots."""

import json
from pathlib import Path
import subprocess
import sys
import time
import traceback

import pytest


REPO_ROOT = Path(__file__).resolve().parent.parent


def _run_graph_check():
    import webview

    from privataph.application import PrivataPHService
    from privataph.bridge import PrivataPHBridge
    from privataph.ui.app import build_direct_html, cleanup_profile_dir, create_temp_profile_dir

    service = PrivataPHService()
    bridge = PrivataPHBridge(service, object())
    profile = create_temp_profile_dir()
    # Expose closure state only in this test page, not in the shipped application.
    html = build_direct_html().replace(
        "// Self-test hooks (no document data persisted)",
        "window.graphForTest = () => cyInstance;"
        "window.renderGraphForTest = renderAutomatonView;"
        "window.renderReferenceForTest = renderAutomatonReference;"
        "window.addEventListener('unhandledrejection', e => { window.graphTestError = String(e.reason); });",
    )
    window = webview.create_window(
        "PrivataPH graph controls check", html=html, js_api=bridge,
        width=1120, height=740, min_size=(880, 600),
    )
    result = {"ok": False}

    def wait_for(expression):
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            if window.evaluate_js(expression):
                return
            time.sleep(0.05)
        raise AssertionError(f"UI condition timed out: {expression}; "
                             f"error={window.evaluate_js('window.graphTestError || window.__PRIVATAPH_STATE__.error')}")

    def js_check(body):
        actual = window.evaluate_js("(() => {" + body + "})()")
        assert actual is True, (body, window.evaluate_js("""(() => {
            const cy = graphForTest();
            return {arrows: document.getElementById('range-arrow-opacity').value,
                labels: document.getElementById('range-arrow-label-opacity').value,
                hidden: document.getElementById('graph-transitions-hidden').hidden,
                edges: cy && cy.edges().slice(0, 2).map(e => [e.classes(), e.style('visibility'), e.visible()]),
                nodesVisible: cy && cy.nodes().every(n => n.visible()),
                nodeBox: cy && cy.nodes().renderedBoundingBox(),
                graphBox: cy && cy.elements().renderedBoundingBox(),
                canvas: cy && {w: cy.width(), h: cy.height()},
                positions: cy && cy.nodes().slice(0, 3).map(n => n.position()),
                zoom: cy && cy.zoom(), pan: cy && cy.pan(),
                appearance: cy && {size: cy.nodes().first().width(), font: cy.nodes().first().style('font-size'),
                    labelWidth: Math.max(...cy.nodes().map(n => n.boundingBox({includeNodes: false, includeLabels: true, includeOverlays: false, includeUnderlays: false}).w)),
                    edgeFont: cy.edges().first().style('font-size'), selected: document.getElementById('select-graph-state').value,
                    viewportBefore: window.fitted},
                sameSnapshot: window.graphSnapshot && graphSnapshot() === window.beforeGraph};
        })()"""))

    def set_opacity(arrows, labels):
        window.evaluate_js(f"""(() => {{
            for (const [id, value] of [['range-arrow-opacity', {arrows}], ['range-arrow-label-opacity', {labels}]]) {{
                const slider = document.getElementById(id);
                slider.value = value;
                slider.dispatchEvent(new Event('input'));
            }}
        }})()""")
        wait_for(f"graphForTest().edges().every(e => Number(e.style('line-opacity')) === (e.hasClass('active-edge') ? 1 : {arrows / 100}) && Number(e.style('text-opacity')) === (e.hasClass('active-edge') ? 1 : {labels / 100}))")

    def check_selection(state_id, expected, arrows, labels):
        incoming = [e["id"] for e in expected["edges"] if e["target"] == state_id]
        outgoing = [e["id"] for e in expected["edges"] if e["source"] == state_id]
        incident = sorted(set(incoming + outgoing))
        wait_for("graphForTest().edges().filter(e => e.source().id() === " + json.dumps(state_id) +
                 " || e.target().id() === " + json.dumps(state_id) +
                 ").every(e => Number(e.style('line-opacity')) === 1 && Number(e.style('text-opacity')) === 1)")
        actual = window.evaluate_js("""(() => {
            const cy = graphForTest();
            return {
                revealed: cy.edges('.incoming-edge, .outgoing-edge, .loop-edge').map(e => e.id()).sort(),
                edges: cy.edges().map(e => ({id: e.id(), classes: e.classes(),
                    line: Number(e.style('line-opacity')), text: Number(e.style('text-opacity')),
                    arrow: e.style('target-arrow-shape'), z: Number(e.style('z-index')),
                    background: Number(e.style('text-background-opacity')), color: e.style('line-color'),
                    label: e.data('label')})),
                status: document.getElementById('graph-selection-status').textContent,
                hidden: document.getElementById('graph-selection-status').hidden,
                unchanged: graphSnapshot() === beforeGraph
            };
        })()""")
        assert actual["revealed"] == incident
        assert not actual["hidden"] and actual["unchanged"]
        assert f"{len(incoming)} incoming, {len(outgoing)} outgoing" in actual["status"]
        for edge, exported in zip(actual["edges"], expected["edges"], strict=True):
            is_incident = edge["id"] in incident
            is_active = "active-edge" in edge["classes"]
            is_revealed = is_incident or is_active
            assert edge["label"] == exported["label"]
            assert edge["line"] == (1 if is_revealed else arrows / 100)
            assert edge["text"] == (1 if is_revealed else labels / 100)
            assert edge["arrow"] == ("triangle" if is_revealed or arrows > 0 else "none")
            assert edge["z"] == (2 if is_active else 1 if is_incident else 0)
            assert edge["background"] == pytest.approx(0.9 if is_revealed else 0.9 * labels / 100)
            if not is_incident:
                continue
            loop = edge["id"] in incoming and edge["id"] in outgoing
            direction = "loop-edge" if loop else "incoming-edge" if edge["id"] in incoming else "outgoing-edge"
            assert direction in edge["classes"]
            color = "rgb(191,135,0)" if "active-edge" in edge["classes"] else {
                "loop-edge": "rgb(22,118,125)", "incoming-edge": "rgb(9,105,218)",
                "outgoing-edge": "rgb(130,80,223)",
            }[direction]
            assert edge["color"] == color

    def check_references():
        assert window.evaluate_js("!document.getElementById('pattern-definitions').open && !document.getElementById('construction-statistics').open")
        window.evaluate_js("document.getElementById('pattern-definitions').open = true; document.getElementById('construction-statistics').open = true")
        families = ['COMBINED'] + [pattern.id for pattern in service.catalog.patterns]
        for family in families:
            for stage in ('epsilon_nfa', 'dfa', 'completed_dfa', 'minimized_dfa'):
                data = service.automaton_view(family, stage)
                window.evaluate_js(f"window.renderReferenceForTest({json.dumps(data)})")
                actual = window.evaluate_js("""(() => ({
                  definitions: Array.from(document.querySelectorAll('#pattern-definitions-body tr')).map(row => Array.from(row.children).map(cell => cell.textContent)),
                  counts: Array.from(document.querySelectorAll('#construction-statistics-body tr')).map(row => [row.children[1].textContent, row.children[2].textContent]),
                  selectedIndex: Array.from(document.querySelectorAll('#construction-statistics-body tr')).findIndex(row => row.getAttribute('aria-current') === 'true'),
                  selectedCount: document.querySelectorAll('#construction-statistics-body tr[aria-current=true]').length,
                  explanation: document.getElementById('stage-explanation').textContent,
                  maxLength: document.getElementById('pattern-max-length').textContent,
                  labels: document.getElementById('pattern-context-labels').textContent,
                  reduction: document.getElementById('minimization-summary').textContent,
                  stillOpen: document.getElementById('pattern-definitions').open && document.getElementById('construction-statistics').open
                }))()""")
                summary = data['pipeline_summary']
                assert actual['definitions'] == [[variant['id'], variant['expression']] for variant in data['variants']]
                assert actual['counts'] == [[str(item['state_count']), str(item['transition_count'])] for item in summary['stages']]
                assert actual['selectedCount'] == 1
                assert actual['selectedIndex'] == next(index for index, item in enumerate(summary['stages']) if item['stage'] == stage)
                assert actual['explanation']
                assert actual['maxLength'] == f"Maximum match length: {summary['max_display_length']} characters."
                if family == 'COMBINED':
                    assert 'Select an identifier family' in actual['labels']
                else:
                    assert actual['labels'] == 'Context labels: ' + (', '.join(data['context_labels']) or 'None') + '.'
                reduction = summary['minimization_reduction']
                assert actual['reduction'] == f"Minimization removed {reduction['states_removed']} states in {reduction['refinement_passes']} refinement passes."
                assert actual['stillOpen']
        window.evaluate_js(f"window.renderReferenceForTest({json.dumps(service.automaton_view('COMBINED', 'minimized_dfa'))})")
        window.evaluate_js("document.getElementById('pattern-definitions').open = false; document.getElementById('construction-statistics').open = false")

    def check_trace_characters():
        sample = "\U0001f4c4\t<Ref> 000-111-222; 12X\u00a0\nTail 12"
        window.evaluate_js(f"window.__privataphSubmitForTest({json.dumps(sample)})")
        wait_for("window.__PRIVATAPH_STATE__.reviewLoaded && window.__PRIVATAPH_STATE__.traceReady")
        generation = service._generation
        review = service.get_review(generation)
        trace = service.get_trace(generation)
        units = {unit['unit_id']: unit['text'] for unit in review['units']}
        expected = []
        whitespace = {' ': 'Space', '\t': 'Tab', '\n': 'Line break', '\r': 'Carriage return', '\u00a0': 'NBSP'}
        for event in trace['events']:
            consumes = event['action'] == 'HOLD' or (
                event['action'] == 'FLUSH_LITERAL' and event['controller_state_before'] == 'q0' and event['symbol_class_id'] is not None)
            character = units[event['unit_id']][event['position']] if consumes else None
            expected.append(whitespace.get(character, character) if consumes else '\u2014')
        actual = window.evaluate_js("Array.from(document.querySelectorAll('.trace-consumed-character')).map(node => node.textContent)")
        assert actual == expected
        assert {'HOLD', 'FLUSH_LITERAL', 'REMEMBER_ACCEPT', 'EMIT_MASK', 'REPROCESS_SUFFIX'} <= {event['action'] for event in trace['events']}
        assert '\U0001f4c4' in actual and 'Tab' in actual and 'NBSP' in actual
        assert any(event['action'] == 'EMIT_MASK' and event['edge_id'] and value == '\u2014' for event, value in zip(trace['events'], actual))
        assert window.evaluate_js("document.querySelector('#trace-list ref') === null")
        assert service.get_trace(generation) == trace
        assert service.get_review(generation) == review
        assert '000-111-222' not in json.dumps(trace)
        assert window.evaluate_js("document.querySelector('.finding-matched-text').textContent") == '000-111-222'
        # A delayed trace response from a closed session must not repopulate raw UI cells.
        window.evaluate_js("""window.savedTraceApi = window.pywebview.api.trace;
            window.pywebview.api.trace = function () { return new Promise(resolve => { window.resolveOldTrace = resolve; }); };
            document.getElementById('select-trace-scope').dispatchEvent(new Event('change'));
            document.getElementById('btn-close-doc').click();""")
        wait_for("!window.__PRIVATAPH_STATE__.reviewLoaded")
        window.evaluate_js(f"window.resolveOldTrace({json.dumps({'ok': True, 'data': trace})}); window.pywebview.api.trace = window.savedTraceApi; delete window.savedTraceApi; delete window.resolveOldTrace")
        js_check("""
            return document.querySelectorAll('.trace-consumed-character, .finding-matched-text').length === 0
                && !window.__PRIVATAPH_STATE__.traceReady;
        """)

    def check():
        try:
            wait_for("window.__PRIVATAPH_STATE__.ready")
            wait_for("Array.from(document.fonts).filter(face => face.family.includes('Atkinson')).length === 2 && Array.from(document.fonts).filter(face => face.family.includes('Atkinson')).every(face => face.status === 'loaded')")
            js_check("""
                const body = getComputedStyle(document.body);
                const heading = getComputedStyle(document.getElementById('input-heading'));
                const button = getComputedStyle(document.getElementById('btn-analyze-paste'));
                return body.fontFamily.startsWith('"Atkinson Hyperlegible"') && body.fontWeight === '400'
                    && heading.fontFamily.startsWith('"Atkinson Hyperlegible Next"') && heading.fontWeight === '700'
                    && button.fontFamily === body.fontFamily && button.fontWeight === '400'
                    && getComputedStyle(document.getElementById('graph-title')).fontFamily === heading.fontFamily
                    && getComputedStyle(document.querySelector('#pattern-definitions-body code')).fontFamily.includes('Consolas')
                    && document.fonts.check('400 16px "Atkinson Hyperlegible"')
                    && document.fonts.check('700 20px "Atkinson Hyperlegible Next"');
            """)
            check_references()
            js_check("""
                const style = id => getComputedStyle(document.getElementById(id));
                const selected = document.querySelector('input[name="input-format"]:checked + span');
                return getComputedStyle(document.body).backgroundColor === 'rgb(250, 248, 246)'
                    && getComputedStyle(document.body).color === 'rgb(41, 35, 33)'
                    && style('automaton-graph-card').backgroundColor === 'rgb(255, 255, 255)'
                    && style('cy').backgroundColor === 'rgb(255, 255, 255)'
                    && style('highlighted-preview').backgroundColor === 'rgb(255, 255, 255)'
                    && style('paste-input').backgroundColor === 'rgb(255, 255, 255)'
                    && style('paste-input').color === 'rgb(41, 35, 33)'
                    && style('btn-analyze-paste').backgroundColor === 'rgb(184, 68, 53)'
                    && style('btn-export').backgroundColor === 'rgb(240, 237, 233)'
                    && style('btn-export').opacity === '1'
                    && style('btn-export').color === 'rgb(108, 98, 93)'
                    && style('select-stage').borderTopColor === 'rgb(141, 128, 122)'
                    && style('range-arrow-opacity').accentColor === 'rgb(184, 68, 53)'
                    && getComputedStyle(selected).backgroundColor === 'rgb(251, 236, 232)'
                    && getComputedStyle(selected).color === 'rgb(184, 68, 53)'
                    && style('info-banner').backgroundColor === 'rgb(221, 244, 255)'
                    && style('error-banner').color === 'rgb(130, 7, 30)';
            """)
            js_check("""
                return document.getElementById('select-pattern').value === 'COMBINED'
                    && document.getElementById('select-stage').value === 'minimized_dfa'
                    && document.getElementById('graph-title').textContent === 'COMBINED - Minimized DFA';
            """)
            wait_for("graphForTest().edges().every(e => Number(e.style('line-opacity')) === 0 && Number(e.style('text-opacity')) === 0 && e.style('target-arrow-shape') === 'none')")
            js_check("""
                return document.getElementById('range-arrow-opacity').value === '0'
                    && document.getElementById('range-arrow-label-opacity').value === '0'
                    && document.getElementById('arrow-opacity-value').textContent === '0%'
                    && document.getElementById('arrow-label-opacity-value').textContent === '0%'
                    && !document.getElementById('graph-transitions-hidden').hidden;
            """)
            set_opacity(100, 100)
            window.evaluate_js("document.getElementById('tab-btn-automata').click()")
            # The initial hidden-tab graph must have valid geometry at either size.
            for width, height in ((1120, 740), (880, 600)):
                window.resize(width, height)
                time.sleep(0.15)
                window.evaluate_js("document.getElementById('btn-graph-fit').click()")
                js_check("""
                    const panel = document.getElementById('panel-automata');
                    const grid = panel.querySelector('.automata-grid');
                    const graph = document.getElementById('automaton-graph-card');
                    const trace = grid.querySelector('aside');
                    const selectors = panel.querySelectorAll('.automata-selectors select');
                    return getComputedStyle(panel).rowGap === '24px'
                        && getComputedStyle(grid).gap === '16px'
                        && getComputedStyle(grid).alignItems === 'start'
                        && Math.abs(selectors[0].getBoundingClientRect().width - selectors[1].getBoundingClientRect().width) < 1
                        && getComputedStyle(graph).paddingLeft === '24px'
                        && getComputedStyle(trace).paddingLeft === '24px'
                        && getComputedStyle(graph).marginBottom === '0px'
                        && document.documentElement.scrollWidth <= innerWidth + 1;
                """)
                js_check("""
                    const cy = graphForTest();
                    const box = cy.nodes().renderedBoundingBox();
                    return cy.nodes().every(n => Number.isFinite(n.position('x')) && Number.isFinite(n.position('y')))
                        && box.w > 0 && box.h > 0;
                """)
            window.evaluate_js("window.__privataphSubmitForTest('TIN: 000-111-222')")
            wait_for("window.__PRIVATAPH_STATE__.reviewLoaded")
            generation = window.evaluate_js("window.__PRIVATAPH_STATE__.generation")
            finding_id = service.get_review(generation)["findings"][0]["finding_id"]
            window.evaluate_js("window.__privataphInspectTraceForTest(" + json.dumps(finding_id) + ")")
            wait_for("window.__PRIVATAPH_STATE__.traceReady")
            expected = service.automaton_view("COMBINED", "minimized_dfa")["view"]
            edge_labels = {e["id"]: e["label"] for e in expected["edges"]}
            set_opacity(0, 0)
            window.evaluate_js("""(() => {
                const cy = graphForTest();
                window.traceGeometry = JSON.stringify({nodes: cy.nodes().map(n => [n.id(), n.position()]), zoom: cy.zoom(), pan: cy.pan()});
            })()""")
            for index, event in enumerate(service.get_trace(generation, finding_id)["events"]):
                window.evaluate_js(f"document.getElementById('trace-list').children[{index}].click()")
                actual = window.evaluate_js("""(() => {
                    const cy = graphForTest();
                    return {
                        active: cy.edges('.active-edge').map(e => ({id: e.id(), label: e.data('label'),
                            line: Number(e.style('line-opacity')), text: Number(e.style('text-opacity')),
                            arrow: e.style('target-arrow-shape'), z: Number(e.style('z-index'))})),
                        othersHidden: cy.edges().not('.active-edge').every(e => Number(e.style('line-opacity')) === 0 && Number(e.style('text-opacity')) === 0 && e.style('target-arrow-shape') === 'none'),
                        stationary: JSON.stringify({nodes: cy.nodes().map(n => [n.id(), n.position()]), zoom: cy.zoom(), pan: cy.pan()}) === traceGeometry,
                        notice: document.getElementById('graph-transitions-hidden').textContent
                    };
                })()""")
                assert actual["othersHidden"] and actual["stationary"]
                if event["edge_id"]:
                    assert actual["active"] == [{"id": event["edge_id"], "label": edge_labels[event["edge_id"]],
                                                 "line": 1, "text": 1, "arrow": "triangle", "z": 2}]
                    assert "Current trace arrow and label are fully visible" in actual["notice"]
                else:
                    assert actual["active"] == []
            window.evaluate_js("document.getElementById('btn-trace-reset').click()")
            window.evaluate_js("window.__privataphNextTraceStep()")
            js_check("""
                const cy = graphForTest();
                window.graphSnapshot = () => JSON.stringify({
                    nodes: cy.nodes().map(n => [n.id(), n.position()]),
                    edges: cy.edges().map(e => [e.id(), e.source().id(), e.target().id()]),
                    active: cy.elements('.active-node, .active-edge').map(e => e.id()),
                    trace: window.__PRIVATAPH_STATE__.traceIndex
                });
                window.beforeGraph = graphSnapshot();
                return cy.nodes().every(n => Number.isFinite(n.position('x')) && Number.isFinite(n.position('y')))
                    && cy.elements('.active-edge').length === 1
                    && window.__PRIVATAPH_STATE__.traceIndex > 0;
            """)
            assert window.evaluate_js("graphForTest().nodes().map(n => n.id())") == [n["id"] for n in expected["nodes"]]
            assert window.evaluate_js("graphForTest().edges().map(e => e.id())") == [e["id"] for e in expected["edges"]]
            # Canvas labels contain IDs only; all format tags remain available on demand.
            assert window.evaluate_js("graphForTest().nodes().map(n => n.data('label'))") == [f"s{n['state_id']}" for n in expected["nodes"]]
            for node in expected["nodes"]:
                if node["accepting_tags"]:
                    details = window.evaluate_js("graphForTest().getElementById(" + json.dumps(node["id"]) + ").data('details')")
                    assert ", ".join(node["accepting_tags"]) in details
            js_check("""
                const cy = graphForTest();
                window.acceptingState = cy.nodes('[role = "accepting"]').first();
                acceptingState.emit('mouseover');
                return document.getElementById('cy').title === acceptingState.data('details')
                    && document.getElementById('graph-state-details').textContent === acceptingState.data('details')
                    && !document.getElementById('graph-state-details').hidden
                    && graphSnapshot() === beforeGraph;
            """)
            js_check("""
                acceptingState.emit('mouseout');
                return document.getElementById('graph-state-details').hidden
                    && !document.getElementById('cy').hasAttribute('title');
            """)
            js_check("""
                acceptingState.emit('tap');
                acceptingState.emit('mouseover');
                acceptingState.emit('mouseout');
                return !document.getElementById('graph-state-details').hidden
                    && document.getElementById('select-graph-state').value === acceptingState.id();
            """)
            js_check("""
                const select = document.getElementById('select-graph-state');
                select.value = '';
                select.dispatchEvent(new Event('change'));
                if (!document.getElementById('graph-state-details').hidden) return false;
                select.focus();
                select.value = acceptingState.id();
                select.dispatchEvent(new Event('change'));
                return document.activeElement === select
                    && document.getElementById('graph-state-details').textContent === acceptingState.data('details')
                    && graphSnapshot() === beforeGraph;
            """)

            # Selection overrides opacity only for direct neighbours, including self-loops.
            window.evaluate_js("graphForTest().emit('tap'); true")
            set_opacity(0, 0)
            selected_id = window.evaluate_js("graphForTest().edges('.active-edge').first().target().id()")
            window.evaluate_js("graphForTest().getElementById(" + json.dumps(selected_id) + ").emit('tap'); true")
            check_selection(selected_id, expected, 0, 0)
            # Moving sliders while selected keeps the connected edges revealed.
            window.evaluate_js("""(() => {
                for (const [id, value] of [['range-arrow-opacity', 25], ['range-arrow-label-opacity', 65]]) {
                    const slider = document.getElementById(id);
                    slider.value = value;
                    slider.dispatchEvent(new Event('input'));
                }
            })()""")
            check_selection(selected_id, expected, 25, 65)
            loop_id = next(e["source"] for e in expected["edges"] if e["source"] == e["target"])
            window.evaluate_js("document.getElementById('select-graph-state').value = " + json.dumps(loop_id) +
                               "; document.getElementById('select-graph-state').dispatchEvent(new Event('change'))")
            check_selection(loop_id, expected, 25, 65)
            window.evaluate_js("document.getElementById('select-graph-state').dispatchEvent(new KeyboardEvent('keydown', {key: 'Escape', bubbles: true}))")
            wait_for("graphForTest().edges().every(e => Number(e.style('line-opacity')) === (e.hasClass('active-edge') ? 1 : 0.25) && Number(e.style('text-opacity')) === (e.hasClass('active-edge') ? 1 : 0.65))")
            js_check("""
                return document.getElementById('select-graph-state').value === ''
                    && document.getElementById('graph-selection-status').hidden
                    && graphForTest().edges('.incoming-edge, .outgoing-edge, .loop-edge').length === 0;
            """)
            window.evaluate_js("graphForTest().getElementById(" + json.dumps(selected_id) + ").emit('tap'); true")
            check_selection(selected_id, expected, 25, 65)
            window.evaluate_js("graphForTest().emit('tap'); true")
            wait_for("graphForTest().edges().every(e => Number(e.style('line-opacity')) === (e.hasClass('active-edge') ? 1 : 0.25) && Number(e.style('text-opacity')) === (e.hasClass('active-edge') ? 1 : 0.65))")
            js_check("return document.getElementById('select-graph-state').value === '' && document.getElementById('graph-selection-status').hidden;")

            for width, height in ((1120, 740), (880, 600)):
                window.resize(width, height)
                time.sleep(0.15)
                window.evaluate_js("""(() => {
                    const cy = graphForTest();
                    cy.zoom(0.8);
                    cy.pan({x: 71, y: 53});
                    window.beforeViewport = JSON.stringify({zoom: cy.zoom(), pan: cy.pan()});
                })()""")
                for arrows, labels in ((0, 0), (25, 0), (0, 65), (35, 70), (100, 100)):
                    set_opacity(arrows, labels)
                    js_check(f"""
                        const cy = graphForTest();
                        return graphSnapshot() === beforeGraph
                            && JSON.stringify({{zoom: cy.zoom(), pan: cy.pan()}}) === beforeViewport
                            && cy.edges().every(e => Math.abs(Number(e.style('text-background-opacity')) - (e.hasClass('active-edge') ? 0.9 : {0.9 * labels / 100})) < 0.001)
                            && cy.edges().every(e => e.style('target-arrow-shape') === (e.hasClass('active-edge') ? 'triangle' : '{"triangle" if arrows else "none"}'))
                            && document.getElementById('arrow-opacity-value').textContent === '{arrows}%'
                            && document.getElementById('arrow-label-opacity-value').textContent === '{labels}%';
                    """)
                set_opacity(0, 0)
                js_check("""
                    return graphForTest().nodes().every(n => n.visible())
                        && !document.getElementById('graph-transitions-hidden').hidden
                        && graphSnapshot() === beforeGraph;
                """)
                js_check("""
                    const cy = graphForTest();
                    document.getElementById('tab-btn-review').click();
                    document.getElementById('tab-btn-automata').click();
                    return JSON.stringify({zoom: cy.zoom(), pan: cy.pan()}) === beforeViewport;
                """)
                window.evaluate_js("""(() => {
                    const cy = graphForTest();
                    document.getElementById('btn-graph-fit').click();
                    window.fitted = JSON.stringify({zoom: cy.zoom(), pan: cy.pan()});
                })()""")
                set_opacity(100, 100)
                js_check("""
                    const cy = graphForTest();
                    document.getElementById('btn-graph-fit').focus();
                    const toolbar = document.querySelector('.graph-controls');
                    return graphSnapshot() === beforeGraph
                        && fitted !== beforeViewport
                        && cy.edges().every(e => Number(e.style('line-opacity')) === 1 && Number(e.style('text-opacity')) === 1)
                        && document.getElementById('graph-transitions-hidden').hidden
                        && document.activeElement.id === 'btn-graph-fit'
                        && toolbar.scrollWidth <= toolbar.clientWidth + 1;
                """)

            # A new stage must fit and retain the existing machine/stage mismatch guard.
            for gap in (8, 48, 96, 24):
                window.evaluate_js(f"""(() => {{
                    const slider = document.getElementById('range-state-gap');
                    slider.value = {gap};
                    slider.dispatchEvent(new Event('input'));
                    slider.dispatchEvent(new Event('change'));
                }})()""")
                js_check(f"""
                    const cy = graphForTest();
                    const before = JSON.parse(beforeGraph);
                    const after = JSON.parse(graphSnapshot());
                    const rows = [...new Set(cy.nodes().map(n => n.position('y')))].sort((a, b) => a - b);
                    const height = cy.nodes().reduce((h, n) => Math.max(h, n.outerHeight()), 0);
                    return rows.slice(1).every((y, i) => y - rows[i] - height >= {gap} - 0.01)
                        && after.nodes.every((node, i) => node[0] === before.nodes[i][0] && node[1].x === before.nodes[i][1].x)
                        && JSON.stringify(after.edges) === JSON.stringify(before.edges)
                        && JSON.stringify(after.active) === JSON.stringify(before.active)
                        && after.trace === before.trace
                        && JSON.stringify({{zoom: cy.zoom(), pan: cy.pan()}}) === fitted
                        && document.getElementById('state-gap-value').textContent === '{gap} px';
                """)
            js_check("return graphSnapshot() === beforeGraph;")

            # Appearance stays usable at both sizes and retains selection/trace/viewport.
            window.evaluate_js("document.querySelector('.graph-appearance').open = true; true")
            window.evaluate_js("graphForTest().getElementById(" + json.dumps(selected_id) + ").emit('tap'); true")
            for width, height in ((1120, 740), (880, 600)):
                window.resize(width, height)
                time.sleep(0.15)
                js_check("""
                    const controls = document.querySelector('.graph-appearance-controls');
                    const cy = graphForTest();
                    window.fitted = JSON.stringify({zoom: cy.zoom(), pan: cy.pan()});
                    document.querySelector('.graph-appearance summary').focus();
                    return controls.scrollWidth <= controls.clientWidth + 1
                        && document.activeElement.matches('.graph-appearance summary');
                """)
                for size, name, label, spacing in ((64, 20, 20, 200), (28, 20, 8, 150), (32, 12, 11, 100)):
                    window.evaluate_js(f"""(() => {{
                        for (const [id, value] of [['range-state-size', {size}], ['range-state-name-size', {name}],
                                ['range-transition-label-size', {label}], ['range-state-spacing', {spacing}]]) {{
                            const slider = document.getElementById(id);
                            slider.value = value;
                            slider.dispatchEvent(new Event('input'));
                            slider.dispatchEvent(new Event('change'));
                        }}
                    }})()""")
                    js_check(f"""
                        const cy = graphForTest();
                        const before = JSON.parse(beforeGraph), after = JSON.parse(graphSnapshot());
                        return cy.nodes().every(n => n.width() === {size} && n.height() === {size}
                            && n.boundingBox({{includeNodes: false, includeLabels: true, includeOverlays: false, includeUnderlays: false}}).w <= {size} - 4 + 0.01
                            && Number.isFinite(n.position('x')) && Number.isFinite(n.position('y')))
                            && cy.edges().every(e => Number(e.style('font-size').replace('px', '')) === {label})
                            && document.getElementById('state-size-value').textContent === '{size} px'
                            && document.getElementById('transition-label-size-value').textContent === '{label} px'
                            && document.getElementById('state-spacing-value').textContent === '{spacing}%'
                            && document.getElementById('select-graph-state').value === {json.dumps(selected_id)}
                            && JSON.stringify(after.edges) === JSON.stringify(before.edges)
                            && JSON.stringify(after.active) === JSON.stringify(before.active)
                            && after.trace === before.trace
                            && JSON.stringify({{zoom: cy.zoom(), pan: cy.pan()}}) === fitted
                            && (cy.edges('.incoming-edge, .outgoing-edge, .loop-edge').every(e => Number(e.style('line-opacity')) === 1));
                    """)
                    if size == 28:
                        js_check("return !document.getElementById('graph-name-size-limit').hidden && document.getElementById('range-state-name-size').value === '20';")
                    if spacing > 100:
                        js_check("""
                            const before = JSON.parse(beforeGraph).nodes.map(n => n[1]);
                            const after = graphForTest().nodes().map(n => n.position());
                            const span = (points, axis) => Math.max(...points.map(p => p[axis])) - Math.min(...points.map(p => p[axis]));
                            return span(after, 'x') > span(before, 'x') && span(after, 'y') > span(before, 'y');
                        """)
                js_check("return graphSnapshot() === beforeGraph;")
                js_check("""
                    const cy = graphForTest();
                    const zoom = cy.zoom(), pan = {...cy.pan()};
                    const centre = {x: (cy.width() / 2 - pan.x) / zoom, y: (cy.height() / 2 - pan.y) / zoom};
                    const plus = document.getElementById('btn-graph-zoom-in');
                    const minus = document.getElementById('btn-graph-zoom-out');
                    plus.focus(); plus.click();
                    const plusBounds = plus.getBoundingClientRect();
                    const hitTarget = document.elementFromPoint(plusBounds.left + plusBounds.width / 2, plusBounds.top + plusBounds.height / 2);
                    const clickable = hitTarget === plus || plus.contains(hitTarget);
                    const centred = Math.abs((cy.width() / 2 - cy.pan('x')) / cy.zoom() - centre.x) < 0.001
                        && Math.abs((cy.height() / 2 - cy.pan('y')) / cy.zoom() - centre.y) < 0.001;
                    const enlarged = cy.zoom() > zoom;
                    minus.click();
                    const reversed = Math.abs(cy.zoom() - zoom) < 0.000001;
                    cy.zoom(cy.maxZoom());
                    const maxDisabled = plus.disabled && !minus.disabled;
                    plus.click();
                    const maxClamped = cy.zoom() === cy.maxZoom();
                    cy.zoom(cy.minZoom());
                    const minDisabled = minus.disabled && !plus.disabled;
                    minus.click();
                    const minClamped = cy.zoom() === cy.minZoom();
                    document.getElementById('btn-graph-fit').click();
                    const fittedBox = cy.elements().renderedBoundingBox();
                    const fits = fittedBox.w <= cy.width() + 1 && fittedBox.h <= cy.height() + 1;
                    const bounds = document.querySelector('.graph-zoom-controls').getBoundingClientRect();
                    const canvas = document.getElementById('cy').getBoundingClientRect();
                    cy.zoom(zoom); cy.pan(pan);
                    return clickable && enlarged && centred && reversed && minDisabled && maxDisabled && minClamped && maxClamped && fits
                        && bounds.right <= canvas.right && bounds.bottom <= canvas.bottom
                        && bounds.left > canvas.left + canvas.width / 2 && bounds.top > canvas.top + canvas.height / 2
                        && document.activeElement === plus
                        && graphSnapshot() === beforeGraph
                        && document.getElementById('select-graph-state').value !== '';
                """)

            # Spacing is applied on release, not while dragging, and pauses playback.
            window.evaluate_js("""(() => {
                const slider = document.getElementById('range-state-spacing');
                slider.value = 150;
                slider.dispatchEvent(new Event('input'));
            })()""")
            js_check("return graphSnapshot() === beforeGraph;")
            window.evaluate_js("""(() => {
                document.getElementById('btn-trace-play').click();
                document.getElementById('range-state-spacing').dispatchEvent(new Event('change'));
            })()""")
            js_check("return document.getElementById('btn-trace-play').textContent === 'Play' && window.__PRIVATAPH_STATE__.traceIndex === JSON.parse(beforeGraph).trace;")
            window.evaluate_js("document.getElementById('range-state-name-size').value = 16; document.getElementById('range-state-name-size').dispatchEvent(new Event('input')); true")

            window.evaluate_js("graphForTest().getElementById(" + json.dumps(selected_id) + ").emit('tap'); true")
            window.evaluate_js("""
                document.getElementById('select-stage').value = 'epsilon_nfa';
                document.getElementById('select-stage').dispatchEvent(new Event('change'));
            """)
            wait_for("document.getElementById('graph-title').textContent === 'COMBINED - Thompson ε-NFA'")
            js_check("""
                return document.getElementById('select-graph-state').value === ''
                    && document.getElementById('graph-selection-status').hidden
                    && !document.getElementById('trace-mismatch-notice').hidden
                    && graphForTest().elements('.active-edge, .active-node').length === 0;
            """ if not service.automaton_view("COMBINED", "epsilon_nfa")["view"]["diagram_suppressed"] else """
                return document.getElementById('select-graph-state').value === ''
                    && document.getElementById('graph-selection-status').hidden
                    && !document.getElementById('trace-mismatch-notice').hidden
                    && graphForTest() === null;
            """)

            # Exercise suppression independently of the catalog's current graph size.
            suppressed = service.automaton_view("COMBINED", "minimized_dfa")
            suppressed["view"].update(diagram_suppressed=True, nodes=[], edges=[])
            window.evaluate_js("renderGraphForTest(" + json.dumps(suppressed) + ")")
            js_check("""
                return document.getElementById('range-arrow-opacity').disabled
                    && document.getElementById('range-arrow-label-opacity').disabled
                    && document.getElementById('range-state-gap').disabled
                    && Array.from(document.querySelectorAll('.graph-appearance input')).every(n => n.disabled)
                    && document.getElementById('btn-graph-fit').disabled
                    && document.getElementById('btn-graph-zoom-in').disabled
                    && document.getElementById('btn-graph-zoom-out').disabled
                    && document.getElementById('select-graph-state').disabled
                    && document.getElementById('graph-state-details').textContent === ''
                    && document.getElementById('graph-selection-status').hidden
                    && !document.getElementById('cy').hasAttribute('title')
                    && document.getElementById('graph-transitions-hidden').hidden;
            """)
            window.evaluate_js("renderGraphForTest(" + json.dumps(service.automaton_view("PHILSYS_PCN", "minimized_dfa")) + ")")
            js_check("""
                return !document.getElementById('range-arrow-opacity').disabled
                    && !document.getElementById('range-arrow-label-opacity').disabled
                    && !document.getElementById('btn-graph-fit').disabled
                    && !document.getElementById('btn-graph-zoom-in').disabled
                    && !document.getElementById('btn-graph-zoom-out').disabled
                    && graphForTest().edges().every(e => Number(e.style('line-opacity')) === 1 && Number(e.style('text-opacity')) === 1)
                    && Number.isFinite(graphForTest().zoom());
            """)
            js_check("""
                return document.getElementById('range-state-spacing').value === '150'
                    && document.getElementById('range-state-name-size').value === '16'
                    && graphForTest().nodes().every(n => n.width() === 32 && n.height() === 32)
                    && graphForTest().nodes().every(n => Number(n.style('font-size').replace('px', '')) <= 16)
                    && document.getElementById('state-name-size-value').textContent === graphForTest().nodes().first().style('font-size').replace('px', ' px')
                    && Array.from(document.querySelectorAll('.graph-appearance input')).every(n => !n.disabled);
            """)
            # Closing a document clears graph selection and trace-derived decoration.
            window.evaluate_js("graphForTest().nodes().first().emit('tap').emit('mouseover'); true")
            window.evaluate_js("document.getElementById('btn-close-doc').click()")
            wait_for("!window.__PRIVATAPH_STATE__.reviewLoaded && !window.__PRIVATAPH_STATE__.traceReady")
            js_check("""
                return document.getElementById('select-graph-state').value === ''
                    && document.getElementById('graph-selection-status').hidden
                    && document.getElementById('graph-state-details').textContent === ''
                    && !document.getElementById('cy').hasAttribute('title')
                    && document.getElementById('trace-list').children.length === 0
                    && graphForTest().elements('.incoming-edge, .outgoing-edge, .loop-edge, .active-node, .active-edge').length === 0
                    && document.getElementById('range-state-spacing').value === '150'
                    && document.getElementById('range-state-name-size').value === '16';
            """)
            check_trace_characters()
            result["ok"] = True
        except Exception:
            result["error"] = traceback.format_exc()
        finally:
            service.shutdown()
            window.destroy()

    try:
        webview.start(check, gui="edgechromium", http_server=False, private_mode=True, storage_path=str(profile))
    finally:
        service.shutdown()
        result["cleaned"] = not cleanup_profile_dir(profile)["profile_dir_exists_after_exit"]
    print(json.dumps(result))


@pytest.mark.skipif(sys.platform != "win32", reason="Requires Windows WebView2")
def test_graph_visibility_fit_trace_and_cleanup():
    proc = subprocess.run(
        [sys.executable, "-c", "import runpy; runpy.run_path('tests/test_graph_controls.py')['_run_graph_check']()"],
        cwd=REPO_ROOT, capture_output=True, text=True, timeout=90,
    )
    assert proc.returncode == 0, f"{proc.stdout}\n{proc.stderr}"
    result = json.loads(proc.stdout.strip().splitlines()[-1])
    assert result["ok"], result.get("error")
    assert result["cleaned"]
