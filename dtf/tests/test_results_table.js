const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

const source = fs.readFileSync(
    path.join(__dirname, '..', 'static', 'dtf', 'results_table.js'),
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

    append(value) {
        this.children.push(value);
        return this;
    }

    empty() {
        this.children = [];
        return this;
    }

    find() {
        return this;
    }

    text(value) {
        this.textContent = value;
        return this;
    }

    on(eventName, handler) {
        this.handlers[eventName] = handler;
        return this;
    }

    off() {
        return this;
    }

    prop() {
        return this;
    }

    data(name, value) {
        if (value === undefined) {
            return this.dataValues[name];
        }
        this.dataValues[name] = value;
        return this;
    }

    remove() {
        this.removed = true;
        return this;
    }
}

test('preserves the source link when updating global references', () => {
    let renderedReference;
    const tableCell = {
        empty() {
            return this;
        },
        append(value) {
            renderedReference = value;
            return this;
        },
    };
    const emptyCollection = {
        length: 0,
        first() {
            return this;
        },
        remove() {
            return this;
        },
    };
    const row = {
        getAttribute() {
            return '0';
        },
    };
    const $ = selector => {
        if (selector === '#resultsTable > tbody > tr') {
            return {
                each(callback) {
                    callback(0, row);
                },
            };
        }
        return {
            find(selector) {
                if (selector === '#tableDataGlobalReference') {
                    return {
                        first() {
                            return tableCell;
                        },
                    };
                }
                return emptyCollection;
            },
        };
    };
    const context = {
        $,
        disposeTimeSeriesPreviews() {},
        initializeTimeSeriesPreviews() {},
        renderTestResultValue: (projectSlug, value, sourceId) => ({
            projectSlug,
            value,
            sourceId,
        }),
    };
    vm.runInNewContext(
        `${source}\nupdateResultsTableReferences("project", testResults, measurements);`,
        {
            ...context,
            testResults: [{ name: 'temperature' }],
            measurements: [{
                name: 'temperature',
                value: { type: 'integer', data: 23 },
                source: 42,
            }],
        },
    );

    assert.deepEqual(
        JSON.parse(JSON.stringify(renderedReference)),
        {
            projectSlug: 'project',
            value: { type: 'integer', data: 23 },
            sourceId: 42,
        },
    );
});

test('adds one row chart button carrying result and both reference values', () => {
    const tableBody = new FakeElement('tbody');
    let chartRequest;
    const $ = selector => {
        if (selector instanceof FakeElement) {
            return selector;
        }
        if (selector === '#resultsTable') {
            return {
                find: () => tableBody,
                off: () => ({
                    on() {
                        return this;
                    },
                }),
            };
        }
        if (selector === '[id=updateReferenceCheckbox]:checked') {
            return { length: 0 };
        }
        if (selector === '[id=updateReferenceCheckbox]') {
            return { prop() {} };
        }
        const match = selector.match(/^<([a-z]+)>$/i);
        return match ? new FakeElement(match[1]) : new FakeElement('unknown');
    };
    const timeSeries = label => ({
        type: 'timeseries',
        data: { x: [0, 1], y: [label, label + 1] },
    });
    const measurements = [
        {
            name: 'convergence',
            status: 'SU',
            value: timeSeries(1),
            reference: timeSeries(2),
            reference_source: 11,
        },
        {
            name: 'runtime',
            status: 'SU',
            value: { type: 'float', data: 0.25 },
            reference: null,
            reference_source: null,
        },
        {
            name: 'elapsed',
            status: 'SU',
            value: { type: 'duration', data: 'PT1S' },
            reference: null,
            reference_source: null,
        },
        {
            name: 'count',
            status: 'SU',
            value: { type: 'integer', data: 4 },
            reference: null,
            reference_source: null,
        },
        {
            name: 'description',
            status: 'SU',
            value: { type: 'string', data: 'complete' },
            reference: null,
            reference_source: null,
        },
        {
            name: 'screenshot',
            status: 'SU',
            value: { type: 'image', data: 'base64' },
            reference: null,
            reference_source: null,
        },
    ];
    const references = {
        convergence: {
            value: timeSeries(3),
            source: 12,
        },
        runtime: {
            value: { type: 'float', data: 0.2 },
            source: 13,
        },
    };

    vm.runInNewContext(
        `${source}\nbuildResultsTable("project", 10, measurements, references, false);`,
        {
            $,
            measurements,
            references,
            renderStatusBadge: () => new FakeElement('badge'),
            renderTestResultValue: () => new FakeElement('rendered-value'),
            showTestMeasurementTimeSeries: (name, values) => {
                chartRequest = { name, values };
            },
            disposeTimeSeriesPreviews() {},
            initializeTimeSeriesPreviews() {},
            updateReferenceUpdateButtonState() {},
        },
    );

    const nameActions = tableBody.children[0].children[1].children[0].children[1];
    const chartButtons = nameActions.children.filter(child => child.tag === 'button');
    assert.equal(chartButtons.length, 1);
    assert.equal(nameActions.children.filter(child => child.tag === 'a').length, 0);
    chartButtons[0].handlers.click.call(chartButtons[0]);

    const scalarNameActions = tableBody.children[1].children[1].children[0].children[1];
    assert.equal(
        scalarNameActions.children.filter(child => child.tag === 'button').length,
        0,
    );
    assert.equal(scalarNameActions.children.filter(child => child.tag === 'a').length, 1);
    assert.match(
        scalarNameActions.children.find(child => child.tag === 'a').attributes.href,
        /\/project\/tests\/10\/history\?measurement_name=runtime$/,
    );

    for (const rowIndex of [2, 3]) {
        const rowActions = tableBody.children[rowIndex].children[1].children[0].children[1];
        assert.equal(rowActions.children.filter(child => child.tag === 'a').length, 1);
    }

    for (const rowIndex of [4, 5]) {
        const rowActions = tableBody.children[rowIndex].children[1].children[0].children[1];
        assert.equal(rowActions.children.filter(child => child.tag === 'a').length, 0);
    }
    assert.equal(chartRequest.name, 'convergence');
    assert.deepEqual(
        JSON.parse(JSON.stringify(chartRequest.values)),
        {
            Result: measurements[0].value,
            'Reference on submission': measurements[0].reference,
            'Global reference': references.convergence.value,
        },
    );
});
