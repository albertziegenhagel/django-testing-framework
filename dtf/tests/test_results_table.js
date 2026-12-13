const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

const source = fs.readFileSync(
    path.join(__dirname, '..', 'static', 'dtf', 'results_table.js'),
    'utf8',
);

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
            find() {
                return {
                    first() {
                        return tableCell;
                    },
                };
            },
        };
    };
    const context = {
        $,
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
