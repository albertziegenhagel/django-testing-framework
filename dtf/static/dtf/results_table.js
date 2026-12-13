
function hasTimeSeriesValue(values) {
    return Object.values(values).some(value => value?.type === 'timeseries');
}

function supportsMeasurementHistory(value) {
    return ['duration', 'integer', 'float'].includes(value?.type);
}

function createTimeSeriesChartButton(measurementName, values) {
    return $('<button>')
        .attr('type', 'button')
        .attr('class', 'btn btn-outline-dark dtf-btn-xs me-1 time-series-chart-button')
        .attr('title', 'Compare time-series values')
        .attr('aria-label', `Compare time-series values for ${measurementName}`)
        .data('timeSeriesValues', values)
        .on('click', function () {
            showTestMeasurementTimeSeries(
                measurementName,
                $(this).data('timeSeriesValues'),
            );
        })
        .append($('<i>').attr('class', 'bi bi-arrows-angle-expand'));
}

function buildResultsTable(projectSlug, testId, measurements, refMeasurements, canUpdate) {
    let tableBody = $("#resultsTable").find('tbody');

    disposeTimeSeriesPreviews(tableBody[0]);
    tableBody.empty();

    measurements.forEach(function (measurement, resultIndex) {

        let refMeasurement = refMeasurements[measurement['name']];
        if(refMeasurement === undefined || refMeasurement === null) {
            refMeasurement = {value: null, source: null};
        }

        const timeSeriesValues = {
            'Result': measurement['value'],
            'Reference on submission': measurement['reference'],
            'Global reference': refMeasurement['value'],
        };
        const measurementActions = $('<div>')
            .attr('class', 'ms-auto measurement-actions');
        if (supportsMeasurementHistory(measurement['value'])) {
            measurementActions.append($('<a>')
                .attr('class', 'btn btn-outline-dark dtf-btn-xs me-1')
                .attr('href', `/${projectSlug}/tests/${testId}/history?measurement_name=${measurement['name']}`)
                .attr('title', 'View measurement history')
                .append($('<i>')
                    .attr('class', 'bi bi-graph-up')
                )
            );
        }
        if (hasTimeSeriesValue(timeSeriesValues)) {
            measurementActions.append(
                createTimeSeriesChartButton(measurement['name'], timeSeriesValues)
            );
        }

        let row = $('<tr>')
            .attr('class', 'filtered-row')
            .attr('test-result-index', resultIndex)
            .append($('<td>')
                .append(renderStatusBadge(measurement['status']))
            )
            .append($('<td>')
                .attr('class', 'name')
                .append($('<div>')
                    .attr('class', 'd-flex')
                    .append($('<span>')
                        .attr('class', 'name-filter')
                        .text(measurement['name'])
                    )
                    .append(measurementActions)
                )
            )
            .append($('<td>')
                .attr('id', 'tableDataValue')
                .attr('class', 'value value-filter')
                .append(renderTestResultValue(projectSlug, measurement['value'], null))
            )
            .append($('<td>')
                .attr('id', 'tableDataReferenceOnSubmission')
                .attr('class', 'reference-on-submission reference-on-submission-filter')
                .append(renderTestResultValue(projectSlug, measurement['reference'], measurement['reference_source']))
            )
            .append($('<td>')
                .attr('id', 'tableDataGlobalReference')
                .attr('class', 'global-reference global-reference-filter')
                .append(renderTestResultValue(projectSlug, refMeasurement['value'], refMeasurement['source']))
            )
        if(canUpdate) {
            row.append($('<td>')
                .append($('<input>')
                    .attr('id', 'updateReferenceCheckbox')
                    .attr('class', 'form-check-input ms-2 me-2')
                    .attr('type', 'checkbox')
                    .attr('autocomplete', 'off')
                )
            )
        }
        tableBody.append(row);
    });

    initializeTimeSeriesPreviews(tableBody[0]);

    $('#resultsTable')
        .off('change', '[id=updateReferenceCheckbox]')
        .on('change', '[id=updateReferenceCheckbox]', updateReferenceUpdateButtonState);
    updateReferenceUpdateButtonState();
}

function updateReferenceUpdateButtonState() {
    let hasSelectedReferences = $('[id=updateReferenceCheckbox]:checked').length > 0;
    $('#updateSelectedReferencesButton').prop('disabled', !hasSelectedReferences);
}

function updateResultsTableReferences(projectSlug, testResults, refMeasurements) {
    let measurementsByName = {};
    refMeasurements.forEach(function (refMeasurement) {
        measurementsByName[refMeasurement['name']] = {
            value: refMeasurement['value'],
            source: refMeasurement['source']
        };
    });

    let resultsRows = $('#resultsTable > tbody > tr');

    resultsRows.each(function(index, tr) {
        const testResultIndex = tr.getAttribute('test-result-index');
        const testResult = testResults[testResultIndex];
        let refMeasurement = measurementsByName[testResult['name']];
        if(refMeasurement === undefined || refMeasurement === null) {
            refMeasurement = {value: null, source: null};
        }
        const timeSeriesValues = {
            'Result': testResult['value'],
            'Reference on submission': testResult['reference'],
            'Global reference': refMeasurement['value'],
        };

        let globalReferenceData = $(tr).find('#tableDataGlobalReference').first();

        disposeTimeSeriesPreviews(globalReferenceData[0]);
        globalReferenceData.empty();
        globalReferenceData.append(renderTestResultValue(projectSlug, refMeasurement['value'], refMeasurement['source']));
        initializeTimeSeriesPreviews(globalReferenceData[0]);

        const chartButton = $(tr).find('.time-series-chart-button').first();
        if (hasTimeSeriesValue(timeSeriesValues)) {
            if (chartButton.length) {
                chartButton.data('timeSeriesValues', timeSeriesValues);
            } else {
                $(tr).find('.measurement-actions').first().append(
                    createTimeSeriesChartButton(testResult['name'], timeSeriesValues)
                );
            }
        } else {
            chartButton.remove();
        }
    });
}

function toggleAllBoxes(){
    let toggleAllBox = $('#toggleAllReferencesCheckbox')[0];
    let allBoxes = $('[id=updateReferenceCheckbox]');
    for (var i = 0; i < allBoxes.length; i++) {
        if (allBoxes[i].parentElement.parentElement.style.display == "none") {
            continue;
        }
        allBoxes[i].checked = toggleAllBox.checked;
    }
    updateReferenceUpdateButtonState();
}

function uncheckAllBoxes(){
    let toggleAllBox = $('#toggleAllReferencesCheckbox')[0];
    toggleAllBox.checked = false;
    let allBoxes = $('[id=updateReferenceCheckbox]');
    for (var i = 0; i < allBoxes.length; i++) {
        allBoxes[i].checked = false;
    }
    updateReferenceUpdateButtonState();
}

function postReferenceUpdate(csrfToken, testName, testId, testMeasurements, referenceSetId, testReferenceId, projectSlug){
    let data = {
        "test_name": testName,
        "default_source": testId,
        "measurements": []
    }

    let resultsRows = $('#resultsTable > tbody > tr');

    resultsRows.each(function(index, tr) {
        let checkBox = $(tr).find('#updateReferenceCheckbox')[0];
        if(checkBox.checked) {
            const testResultIndex = tr.getAttribute('test-result-index');
            const measurement = testMeasurements[testResultIndex];
            data["measurements"].push({
                "name": measurement['name'],
                "value": measurement['value']
            });
        }
    });

    if (testReferenceId === null) {
        var url = `/api/projects/${projectSlug}/references/${referenceSetId}/tests`;
        var method = "POST";
    }
    else {
        var url = `/api/projects/${projectSlug}/references/${referenceSetId}/tests/${testReferenceId}`;
        var method = "PATCH";
    }
    
    let updatedCount = data["measurements"].length;

    $.ajax({
        beforeSend: function(xhr, settings) {
            xhr.setRequestHeader("X-CSRFToken", csrfToken);
        },
        type: method,
        contentType: "application/json; charset=utf-8",
        url: url,
        data: JSON.stringify(data),
        success: function(result) {
            $.toast({
                type: 'success',
                content: `Successfully updated ${updatedCount} references.`
            });
            updateResultsTableReferences(projectSlug, testMeasurements, result['measurements']);
            uncheckAllBoxes();
        },
        error: function(result) {
            $.toast({
                type: 'danger',
                content: `Failed to update ${updatedCount} references.`
            });
            console.log(result);
        }
    });
}

function updateReferences(csrfToken, testName, testId, testMeasurements, propertyValues, referenceSetId, testReferenceId, projectSlug) {
    if(referenceSetId === null) {
        var data = {
            "property_values" : propertyValues
        };
        $.ajax({
            beforeSend: function(xhr, settings) {
                xhr.setRequestHeader("X-CSRFToken", csrfToken);
            },
            type: 'POST',
            contentType: "application/json; charset=utf-8",
            url: `/api/projects/${projectSlug}/references`,
            data: JSON.stringify(data),
            success: function(result) {
                postReferenceUpdate(csrfToken, testName, testId, testMeasurements, result.id, null, projectSlug);
            },
            error: function(result) {
                $.toast({
                    type: 'danger',
                    content: `Failed to create reference set.`
                });
                console.log(result);
            }
        });
    }
    else {
        postReferenceUpdate(csrfToken, testName, testId, testMeasurements, referenceSetId, testReferenceId, projectSlug)
    }
}
