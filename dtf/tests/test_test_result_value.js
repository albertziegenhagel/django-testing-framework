const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

const source = fs.readFileSync(
    path.join(__dirname, '..', 'static', 'dtf', 'test_result_value.js'),
    'utf8',
);

class FakeElement {
    constructor(tag) {
        this.tag = tag;
        this.attributes = {};
        this.children = [];
        this.handlers = {};
        this.dataValues = {};
    }

    attr(name, value) {
        this.attributes[name] = value;
        return this;
    }

    setAttribute(name, value) {
        this.attributes[name] = value;
    }

    addClass(value) {
        this.attributes.class = value;
        return this;
    }

    append(value) {
        this.children.push(value);
        return this;
    }

    appendChild(value) {
        this.children.push(value);
    }

    on(eventName, handler) {
        this.handlers[eventName] = handler;
        return this;
    }

    text(value) {
        this.textContent = value;
        return this;
    }

    html(value) {
        this.htmlContent = value;
        return this;
    }

    data(name, value) {
        if (value === undefined) {
            return this.dataValues[name];
        }
        this.dataValues[name] = value;
        return this;
    }

    querySelector() {
        return this.children.find(child => child.tag === 'script') ?? null;
    }

    replaceWith(value) {
        this.replacement = value;
    }
}

function loadRenderer() {
    const documentHandlers = {};
    const windowHandlers = {};
    const chartInstances = new Map();
    let chartOption;
    let chartInitOptions;
    let chartInitElement;
    let chartResizeCount = 0;
    let chartDisposed = false;
    let modalShown = false;
    const chartElement = {};
    const $ = value => {
        if (typeof value === 'string') {
            const match = value.match(/^<([a-z]+)>$/i);
            if (match) {
                return new FakeElement(match[1]);
            }
        }
        return value;
    };
    const context = {
        $,
        document: {
            addEventListener(eventName, handler) {
                documentHandlers[eventName] = handler;
            },
            createElementNS(namespace, tag) {
                return new FakeElement(tag);
            },
            getElementById() {
                return chartElement;
            },
            querySelectorAll() {
                return [...chartInstances.keys()].filter(element =>
                    element.attributes?.class === 'time-series-preview'
                );
            },
        },
        parseISO8601Duration(value) {
            return value;
        },
        printISO8601Duration(value) {
            return `formatted ${value}`;
        },
        window: {
            addEventListener(eventName, handler) {
                windowHandlers[eventName] = handler;
            },
        },
        bootstrap: {
            Modal: {
                getOrCreateInstance() {
                    return {
                        show() {
                            modalShown = true;
                        },
                    };
                },
            },
        },
        echarts: {
            init(dom, theme, options) {
                chartInitElement = dom;
                chartInitOptions = options;
                const instance = {
                    setOption(option) {
                        chartOption = option;
                    },
                    dispose() {
                        chartDisposed = true;
                        chartInstances.delete(dom);
                    },
                    resize() {
                        chartResizeCount += 1;
                    },
                };
                chartInstances.set(dom, instance);
                return instance;
            },
            getInstanceByDom(dom) {
                return chartInstances.get(dom) ?? null;
            },
        },
    };
    const renderer = vm.runInNewContext(
        `${source}\n({ buildTimeSeriesChartOption, disposeTimeSeriesPreviews, initializeTimeSeriesPreview, renderReferenceMeasurementValues, renderTestResultValue, renderTestResultValueData, showTestMeasurementTimeSeries })`,
        context,
    );
    return {
        renderer,
        documentHandlers,
        windowHandlers,
        chartElement,
        get chartInitElement() {
            return chartInitElement;
        },
        get chartInitOptions() {
            return chartInitOptions;
        },
        get chartOption() {
            return chartOption;
        },
        get chartDisposed() {
            return chartDisposed;
        },
        get chartResizeCount() {
            return chartResizeCount;
        },
        get modalShown() {
            return modalShown;
        },
    };
}

test('builds an X/Y chart series from a time-series value', () => {
    const { buildTimeSeriesChartOption } = loadRenderer().renderer;
    const option = buildTimeSeriesChartOption({
        'Result': {
            type: 'timeseries',
            data: { x: [0, 2], y: [3, 5] },
        },
        'Reference on submission': {
            type: 'timeseries',
            data: { x: [0, 2], y: [4, 6] },
        },
        'Global reference': {
            type: 'timeseries',
            data: { x: [0, 2], y: [5, 7] },
        },
    });

    assert.deepEqual(
        JSON.parse(JSON.stringify(option.series.map(series => series.data))),
        [
            [[0, 3], [2, 5]],
            [[0, 4], [2, 6]],
            [[0, 5], [2, 7]],
        ],
    );
    assert.deepEqual(
        JSON.parse(JSON.stringify(option.legend)),
        { top: 0 },
    );
    assert.equal(option.xAxis.name, 'X');
    assert.equal(option.yAxis.name, 'Y');
});

test('renders reference values of all supported types on the client', () => {
    const { renderer } = loadRenderer();
    const { renderTestResultValueData, renderTestResultValue } = renderer;

    assert.equal(renderTestResultValueData({ type: 'string', data: 'text' }), 'text');
    assert.equal(renderTestResultValueData({ type: 'integer', data: 7 }), 7);
    assert.equal(renderTestResultValueData({ type: 'float', data: 1.25 }), 1.25);
    assert.equal(
        renderTestResultValueData({ type: 'duration', data: 'PT1S' }),
        'formatted PT1S',
    );
    assert.deepEqual(
        JSON.parse(JSON.stringify(renderTestResultValueData({
            type: 'list',
            data: [1, 2],
        }))),
        [1, 2],
    );

    const renderedImage = renderTestResultValueData({ type: 'image', data: 'base64' });
    assert.equal(renderedImage.tag, 'img');
    assert.equal(renderedImage.attributes.src, 'data:image/png;base64, base64');

    const renderedArray = renderTestResultValueData({
        type: 'ndarray',
        data: {
            shape: [2],
            entries: [
                { type: 'integer', data: 1 },
                { type: 'float', data: 2.5 },
            ],
        },
    });
    assert.equal(renderedArray[0].attributes.class, 'ndarray-value');
    assert.equal(renderedArray[0].children.length, 2);

    const renderedLinkedValue = renderTestResultValue(
        'sample-project',
        { type: 'integer', data: 7 },
        22,
    );
    assert.equal(renderedLinkedValue.attributes.href, '/sample-project/tests/22');
    assert.equal(renderedLinkedValue.attributes.class, 'ref_link');
});

test('renders a time-series preview inside its source-test link', () => {
    const { renderer } = loadRenderer();
    const { renderTestResultValue } = renderer;
    const rendered = renderTestResultValue('sample-project', {
        type: 'timeseries',
        data: { x: [1, 2], y: [4, 8] },
    }, 17);

    assert.equal(rendered.tag, 'a');
    assert.equal(rendered.attributes.href, '/sample-project/tests/17');
    assert.equal(rendered.children[0].tag, 'span');
    assert.equal(rendered.children[0].attributes.class, 'time-series-value-preview');
    const preview = rendered.children[0].children[0];
    assert.equal(preview.attributes.class, 'time-series-preview');
    assert.equal(preview.tag, 'div');

    const harness = loadRenderer();
    const renderedPreview = harness.renderer.renderTestResultValue('sample-project', {
        type: 'timeseries',
        data: { x: [1, 2], y: [4, 8] },
    });
    const chartHost = renderedPreview.children[0];
    harness.renderer.initializeTimeSeriesPreview(chartHost);
    assert.equal(harness.chartInitElement, chartHost);
    assert.deepEqual(
        JSON.parse(JSON.stringify(harness.chartInitOptions)),
        { renderer: 'svg' },
    );
    assert.deepEqual(
        JSON.parse(JSON.stringify(harness.chartOption.series[0].data)),
        [[1, 4], [2, 8]],
    );
    assert.equal(harness.chartOption.xAxis.axisLine.show, true);
    assert.equal(harness.chartOption.yAxis.axisLine.show, true);
    assert.equal(harness.chartOption.xAxis.axisLabel.show, true);
    assert.equal(harness.chartOption.xAxis.axisLabel.margin, 4);
    assert.equal(harness.chartOption.yAxis.axisLabel.margin, 4);
    assert.equal(harness.chartOption.xAxis.axisTick.length, 3);
    assert.equal(harness.chartOption.yAxis.axisTick.length, 3);
    harness.windowHandlers.resize();
    assert.equal(harness.chartResizeCount, 1);
    harness.renderer.disposeTimeSeriesPreviews({
        querySelectorAll: () => [chartHost],
    });
    assert.equal(harness.chartDisposed, true);
});

test('handles empty series and preserves scalar source links', () => {
    const { renderer } = loadRenderer();
    const { buildTimeSeriesChartOption, renderTestResultValue } = renderer;
    const option = buildTimeSeriesChartOption({
        'Result': {
            type: 'timeseries',
            data: { x: [], y: [] },
        },
    });

    assert.deepEqual(JSON.parse(JSON.stringify(option.series[0].data)), []);
    const emptySeries = renderTestResultValue('sample-project', {
        type: 'timeseries',
        data: { x: [], y: [] },
    });
    assert.equal(
        emptySeries.attributes.class,
        'time-series-value-preview time-series-value-preview-unlinked',
    );
    assert.equal(emptySeries.children[0].attributes.class, 'time-series-preview');
    assert.equal(emptySeries.children[0].htmlContent, undefined);

    const renderedScalar = renderTestResultValue(
        'sample-project',
        { type: 'integer', data: 23 },
        18,
    );
    assert.equal(renderedScalar.tag, 'a');
    assert.equal(renderedScalar.attributes.href, '/sample-project/tests/18');
    assert.equal(renderedScalar.attributes.class, 'ref_link');
    assert.equal(renderedScalar.children[0], 23);
});

test('normalizes empty reference values to the existing None display', () => {
    const { renderer } = loadRenderer();
    const valueElement = new FakeElement('script');
    valueElement.textContent = 'null';
    const placeholder = new FakeElement('span');
    placeholder.dataset = {
        projectSlug: 'sample-project',
        source: '22',
    };
    placeholder.children.push(valueElement);
    const container = {
        querySelectorAll(selector) {
            return selector === '.reference-measurement-value' ? [placeholder] : [];
        },
    };

    renderer.renderReferenceMeasurementValues(container);

    assert.equal(placeholder.replacement.tag, 'a');
    assert.equal(placeholder.replacement.attributes.href, '/sample-project/tests/22');
    assert.equal(placeholder.replacement.children[0], 'None');
});

test('rejects malformed or non-finite chart coordinates', () => {
    const { renderer } = loadRenderer();
    const { buildTimeSeriesChartOption } = renderer;

    assert.throws(() => buildTimeSeriesChartOption({
        'Result': {
            type: 'timeseries',
            data: { x: [1], y: [] },
        },
    }), /Invalid time-series value/);
    assert.throws(() => buildTimeSeriesChartOption({
        'Result': {
            type: 'timeseries',
            data: { x: [Number.NaN], y: [1] },
        },
    }), /finite numbers/);
});

test('opens the modal chart and disposes it when the modal closes', () => {
    const harness = loadRenderer();
    const { renderer, documentHandlers } = harness;
    const values = {
        'Result': {
            type: 'timeseries',
            data: { x: [1, 2], y: [2, 4] },
        },
        'Reference on submission': {
            type: 'timeseries',
            data: { x: [1, 2], y: [3, 5] },
        },
        'Global reference': {
            type: 'timeseries',
            data: { x: [1, 2], y: [4, 6] },
        },
    };

    renderer.showTestMeasurementTimeSeries('Convergence', values);
    assert.equal(harness.modalShown, true);

    documentHandlers['shown.bs.modal']({
        target: { id: 'timeSeriesChartModal' },
    });
    assert.deepEqual(
        JSON.parse(JSON.stringify(harness.chartOption.series.map(series => series.data))),
        [
            [[1, 2], [2, 4]],
            [[1, 3], [2, 5]],
            [[1, 4], [2, 6]],
        ],
    );

    documentHandlers['hidden.bs.modal']({
        target: { id: 'timeSeriesChartModal' },
    });
    assert.equal(harness.chartDisposed, true);
});
