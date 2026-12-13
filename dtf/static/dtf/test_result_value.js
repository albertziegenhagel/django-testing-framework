
let activeTimeSeriesChart = null;
let activeTimeSeriesValues = null;

function getTimeSeriesPoints(value) {
    const xValues = value.data?.x;
    const yValues = value.data?.y;
    if (!Array.isArray(xValues) || !Array.isArray(yValues) || xValues.length !== yValues.length) {
        throw new Error('Invalid time-series value.');
    }

    return xValues.map((x, index) => {
        const y = yValues[index];
        if (!Number.isFinite(x) || !Number.isFinite(y)) {
            throw new Error('Time-series coordinates must be finite numbers.');
        }
        return [x, y];
    });
}

function buildTimeSeriesChartOption(value) {
    const series = Object.entries(value)
        .filter(([, measurementValue]) => measurementValue?.type === 'timeseries')
        .map(([name, measurementValue]) => {
            const points = getTimeSeriesPoints(measurementValue);
            return {
                name,
                type: 'line',
                data: points,
                showSymbol: points.length <= 100,
                symbolSize: 6,
            };
        });

    if (series.length === 0) {
        throw new Error('At least one time-series value is required.');
    }

    return {
        tooltip: { trigger: 'axis' },
        legend: { top: 0 },
        grid: { left: 60, right: 24, top: 36, bottom: 60 },
        xAxis: {
            type: 'value',
            name: 'X',
            nameLocation: 'middle',
            nameGap: 32,
        },
        yAxis: {
            type: 'value',
            name: 'Y',
            nameLocation: 'middle',
            nameGap: 42,
        },
        dataZoom: [
            { type: 'inside' },
            { type: 'slider', xAxisIndex: 0 },
        ],
        series,
    };
}

function buildTimeSeriesPreviewOption(value) {
    const points = getTimeSeriesPoints(value);
    return {
        animation: false,
        grid: { left: 3, right: 3, top: 3, bottom: 3 },
        tooltip: { show: false },
        xAxis: {
            type: 'value',
            axisLine: { show: true },
            axisTick: { show: true, length: 3 },
            axisLabel: { show: true, margin: 4 },
            splitLine: { show: false },
        },
        yAxis: {
            type: 'value',
            axisLine: { show: true },
            axisTick: { show: true, length: 3 },
            axisLabel: { show: true, margin: 4 },
            splitLine: { show: false },
        },
        series: [{
            type: 'line',
            data: points,
            showSymbol: points.length === 1,
        }],
    };
}

function renderTimeSeriesPreview(value) {
    return $('<div>')
        .attr('class', 'time-series-preview')
        .attr('aria-hidden', 'true')
        .data('timeSeriesValue', value);
}

function initializeTimeSeriesPreview(preview) {
    const value = $(preview).data('timeSeriesValue');
    if (value === undefined) {
        throw new Error('Time-series preview is missing its value.');
    }

    const option = buildTimeSeriesPreviewOption(value);
    if (option.series[0].data.length === 0) {
        return;
    }

    const existingChart = echarts.getInstanceByDom(preview);
    if (existingChart) {
        existingChart.setOption(option);
        existingChart.resize();
        return;
    }

    const chart = echarts.init(preview, null, { renderer: 'svg' });
    chart.setOption(option);
}

function initializeTimeSeriesPreviews(container) {
    container.querySelectorAll('.time-series-preview').forEach(initializeTimeSeriesPreview);
}

function disposeTimeSeriesPreviews(container) {
    container.querySelectorAll('.time-series-preview').forEach(preview => {
        echarts.getInstanceByDom(preview)?.dispose();
    });
}

function showTestMeasurementTimeSeries(measurementName, values) {
    activeTimeSeriesValues = values;
    document.getElementById('timeSeriesChartModalLabel').textContent =
        `${measurementName} time series`;
    const modal = document.getElementById('timeSeriesChartModal');
    bootstrap.Modal.getOrCreateInstance(modal).show();
}

document.addEventListener('shown.bs.modal', event => {
    if (event.target.id !== 'timeSeriesChartModal' || activeTimeSeriesValues === null) {
        return;
    }

    const chartElement = document.getElementById('timeSeriesChart');
    activeTimeSeriesChart = echarts.init(chartElement);
    activeTimeSeriesChart.setOption(buildTimeSeriesChartOption(activeTimeSeriesValues));
});

document.addEventListener('hidden.bs.modal', event => {
    if (event.target.id !== 'timeSeriesChartModal') {
        return;
    }

    activeTimeSeriesChart?.dispose();
    activeTimeSeriesChart = null;
    activeTimeSeriesValues = null;
});

window.addEventListener('resize', () => {
    activeTimeSeriesChart?.resize();
    document.querySelectorAll('.time-series-preview').forEach(preview => {
        echarts.getInstanceByDom(preview)?.resize();
    });
});

function renderTestResultValueData(value) {
    if(value === undefined || value === null) {
        return "N/A";
    }
    if(value.type === 'string') {
        return value.data;
    }
    else if(value.type === 'integer') {
        return value.data;
    }
    else if(value.type === 'float') {
        return value.data;
    }
    else if(value.type === 'duration') {
        return printISO8601Duration(parseISO8601Duration(value.data));
    }
    else if(value.type === 'list') {
        // backward-compatibility. New data should use 'ndarray'
        // TODO: implement this
        return value.data;
    }
    else if(value.type === 'ndarray') {
        const shape = value.data.shape;
        const entries = value.data.entries.map(entry => renderTestResultValueData(entry));

        const tensorOrder = shape.length;
        const totalCount = shape.reduce((accumulator, currentValue) => accumulator * currentValue, 1);

        const inconsistent = totalCount != entries.length;

        var out = [];

        if(inconsistent || tensorOrder > 3) {
            // Just print a 1D list of all available values
            var size0 = entries.length
            var size1 = 1
            var size2 = 1
            const shapeStr = shape.join(',');
            out.push(`Tensor-${tensorOrder} [${shapeStr}]:`);
        }
        else {
            var size0 = tensorOrder >= 1 ? shape[0] : 1;
            var size1 = tensorOrder >= 2 ? shape[1] : 1;
            var size2 = tensorOrder >= 3 ? shape[2] : 1;
        }

        for(let k = 0; k < size2; k++) {
            var currentTable = $('<table>').addClass('ndarray-value');
            for(let i = 0; i < size0; i++) {
                var currentRow = $('<tr>');
                for(let j = 0; j < size1; j++) {
                    const index = k*(size0*size1)+i*size1+j;
                    currentRow.append($('<td>').append(entries[index]))
                }
                currentTable.append(currentRow)
            }
            out.push(currentTable);
        }
        return out;
    }
    else if(value.type === 'image') {
        return $('<img>')
            .attr('src', `data:image/png;base64, ${value.data}`)
    }
    else {
        return value.data;
    }
}

function renderTestResultValue(project_slug, value, source) {
    if (value?.type === 'timeseries') {
        const hasSource = source !== undefined && source !== null;
        const preview = $('<span>')
            .attr(
                'class',
                hasSource
                    ? 'time-series-value-preview'
                    : 'time-series-value-preview time-series-value-preview-unlinked',
            )
            .append(renderTimeSeriesPreview(value));

        if (hasSource) {
            return $('<a>')
                .attr('href', `/${project_slug}/tests/${source}`)
                .attr('class', 'time-series-source-link')
                .append(preview);
        }
        return preview;
    }

    const valueHtml = renderTestResultValueData(value);

    if(source === undefined || source === null) {
        return valueHtml;
    }
    else {
        return $('<a>')
            .attr('href', `/${project_slug}/tests/${source}`)
            .attr('class', 'ref_link')
            .append(valueHtml);
    }
}

function renderReferenceMeasurementValues(container) {
    container.querySelectorAll('.reference-measurement-value').forEach(element => {
        const valueElement = element.querySelector('script[type="application/json"]');
        if (valueElement === null) {
            throw new Error('Reference measurement value is missing its JSON data.');
        }

        const storedValue = JSON.parse(valueElement.textContent);
        const value = storedValue !== null
            && typeof storedValue === 'object'
            && 'data' in storedValue
            && 'type' in storedValue
            ? storedValue
            : { type: 'string', data: 'None' };
        const rendered = renderTestResultValue(
            element.dataset.projectSlug,
            value,
            element.dataset.source || null,
        );
        $(element).replaceWith(rendered);
    });

    initializeTimeSeriesPreviews(container);
}
