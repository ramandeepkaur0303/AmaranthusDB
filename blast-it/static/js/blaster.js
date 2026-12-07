/*
 * Simple BlasterJS Implementation
 * Lightweight BLAST visualization for BLAST-IT
 */

(function(global) {
    'use strict';
    
    function BlasterJS(options) {
        this.options = options || {};
        this.multipleAlignments = options.multipleAlignments;
        this.alignmentsTable = options.alignmentsTable;
        this.singleAlignment = options.singleAlignment;
        this.callback = options.callback;
        this.xmlData = options.string || '';
        
        console.log('BlasterJS initialized with options:', this.options);
        this.init();
    }
    
    BlasterJS.prototype.init = function() {
        if (this.xmlData) {
            console.log('Parsing XML data...');
            this.parseXML();
        }
    };
    
    BlasterJS.prototype.parseXML = function() {
        try {
            console.log('Starting XML parsing, data length:', this.xmlData.length);
            
            var parser = new DOMParser();
            var xmlDoc = parser.parseFromString(this.xmlData, "text/xml");
            
            // Check for parsing errors
            var parserError = xmlDoc.getElementsByTagName("parsererror");
            if (parserError.length > 0) {
                throw new Error("XML parsing error: " + parserError[0].textContent);
            }
            
            // Check if we have a valid BlastOutput root element
            var blastOutput = xmlDoc.getElementsByTagName("BlastOutput")[0];
            if (!blastOutput) {
                throw new Error("Invalid BLAST XML format: No BlastOutput element found");
            }
            
            console.log('XML parsed successfully, extracting hits...');
            this.renderVisualization(xmlDoc);
        } catch (error) {
            console.error('BlasterJS parsing error:', error);
            this.showError('Error parsing BLAST XML data: ' + error.message);
        }
    };
    
    BlasterJS.prototype.renderVisualization = function(xmlDoc) {
        var hits = this.extractHits(xmlDoc);
        console.log('Extracted', hits.length, 'hits');
        
        if (this.multipleAlignments) {
            this.renderMultipleAlignments(hits);
        }
        
        if (this.alignmentsTable) {
            this.renderAlignmentsTable(hits);
        }
        
        if (this.singleAlignment) {
            this.renderSingleAlignment(hits[0] || null);
        }
    };
    
    BlasterJS.prototype.extractHits = function(xmlDoc) {
        var hits = [];
        var hitElements = xmlDoc.getElementsByTagName('Hit');
        console.log('Found', hitElements.length, 'hit elements');
        
        for (var i = 0; i < Math.min(hitElements.length, 50); i++) {
            var hit = hitElements[i];
            var hitData = {
                id: this.getElementText(hit, 'Hit_id'),
                def: this.getElementText(hit, 'Hit_def'),
                accession: this.getElementText(hit, 'Hit_accession'),
                len: this.getElementText(hit, 'Hit_len'),
                hsps: []
            };
            
            var hspElements = hit.getElementsByTagName('Hsp');
            for (var j = 0; j < hspElements.length; j++) {
                var hsp = hspElements[j];
                hitData.hsps.push({
                    score: this.getElementText(hsp, 'Hsp_score'),
                    evalue: this.getElementText(hsp, 'Hsp_evalue'),
                    identity: this.getElementText(hsp, 'Hsp_identity'),
                    positive: this.getElementText(hsp, 'Hsp_positive'),
                    gaps: this.getElementText(hsp, 'Hsp_gaps'),
                    queryFrom: this.getElementText(hsp, 'Hsp_query-from'),
                    queryTo: this.getElementText(hsp, 'Hsp_query-to'),
                    hitFrom: this.getElementText(hsp, 'Hsp_hit-from'),
                    hitTo: this.getElementText(hsp, 'Hsp_hit-to'),
                    qseq: this.getElementText(hsp, 'Hsp_qseq'),
                    hseq: this.getElementText(hsp, 'Hsp_hseq'),
                    midline: this.getElementText(hsp, 'Hsp_midline')
                });
            }
            
            hits.push(hitData);
        }
        
        return hits;
    };
    
    BlasterJS.prototype.getElementText = function(parent, tagName) {
        var element = parent.getElementsByTagName(tagName)[0];
        return element ? element.textContent || element.innerText || '' : '';
    };
    
    BlasterJS.prototype.renderMultipleAlignments = function(hits) {
        var container = document.getElementById(this.multipleAlignments);
        if (!container) {
            console.error('Multiple alignments container not found:', this.multipleAlignments);
            return;
        }
        
        var html = '<div class="blast-alignments">';
        
        if (hits.length === 0) {
            html += '<div class="alert alert-info"><h4>No Alignments Found</h4><p>No significant alignments were found for your query sequence.</p></div>';
        } else {
            html += '<h4><i class="fa fa-align-left"></i> Multiple Alignments (' + hits.length + ' hits)</h4>';
            html += '<div class="alignments-container">';
            
            hits.forEach(function(hit, index) {
                html += '<div class="alignment-hit panel panel-default" data-hit-index="' + index + '">';
                html += '<div class="panel-heading">';
                html += '<h5 class="panel-title"><strong>' + hit.def + '</strong></h5>';
                html += '<small class="text-muted">ID: ' + hit.id + ' | Length: ' + hit.len + ' bp</small>';
                html += '</div>';
                
                if (hit.hsps && hit.hsps.length > 0) {
                    var bestHsp = hit.hsps[0];
                    html += '<div class="panel-body">';
                    html += '<div class="row">';
                    html += '<div class="col-sm-3"><strong>Score:</strong> ' + bestHsp.score + '</div>';
                    html += '<div class="col-sm-3"><strong>E-value:</strong> ' + bestHsp.evalue + '</div>';
                    html += '<div class="col-sm-3"><strong>Identity:</strong> ' + bestHsp.identity + '</div>';
                    html += '<div class="col-sm-3"><strong>Gaps:</strong> ' + bestHsp.gaps + '</div>';
                    html += '</div>';
                    html += '</div>';
                }
                
                html += '</div>';
            });
            
            html += '</div>';
        }
        
        html += '</div>';
        container.innerHTML = html;
        console.log('Multiple alignments rendered');
    };
    
    BlasterJS.prototype.renderAlignmentsTable = function(hits) {
        var container = document.getElementById(this.alignmentsTable);
        if (!container) {
            console.error('Alignments table container not found:', this.alignmentsTable);
            return;
        }
        
        var html = '<div class="blast-table">';
        
        if (hits.length === 0) {
            html += '<div class="alert alert-info"><h4>No Results</h4><p>No alignments found in BLAST results.</p></div>';
        } else {
            html += '<h4><i class="fa fa-table"></i> Alignments Table (' + hits.length + ' hits)</h4>';
            html += '<div class="table-responsive">';
            html += '<table class="table table-striped table-hover table-bordered">';
            html += '<thead class="thead-dark"><tr>';
            html += '<th>Hit ID</th><th>Description</th><th>Score</th><th>E-value</th><th>Identity</th><th>Length</th><th>Gene Info</th>';
            html += '</tr></thead><tbody>';
            
            hits.forEach(function(hit, index) {
                if (hit.hsps && hit.hsps.length > 0) {
                    var bestHsp = hit.hsps[0];
                    html += '<tr>';
                    html += '<td><code>' + hit.id + '</code></td>';
                    html += '<td>' + hit.def + '</td>';
                    html += '<td><span class="badge badge-primary">' + bestHsp.score + '</span></td>';
                    html += '<td><span class="text-info">' + bestHsp.evalue + '</span></td>';
                    html += '<td><span class="text-success">' + bestHsp.identity + '</span></td>';
                    html += '<td>' + hit.len + '</td>';
                    html += '<td><button class="btn btn-sm btn-info gene-info-btn" data-gene-id="' + hit.id + '" title="View gene details"><i class="fa fa-info-circle"></i> Details</button></td>';
                    html += '</tr>';
                }
            });
            
            html += '</tbody></table>';
            html += '</div>';
        }
        
        html += '</div>';
        container.innerHTML = html;
        
        // Add event listeners for gene info buttons
        this.attachGeneInfoListeners();
        console.log('Alignments table rendered');
    };
    
    BlasterJS.prototype.attachGeneInfoListeners = function() {
        var geneInfoBtns = document.querySelectorAll('.gene-info-btn');
        geneInfoBtns.forEach(function(btn) {
            btn.addEventListener('click', function(e) {
                e.preventDefault();
                var geneId = this.getAttribute('data-gene-id');
                console.log('Gene info requested for:', geneId);
                showGeneInfo(geneId);
            });
        });
    };
    
    BlasterJS.prototype.renderSingleAlignment = function(hit) {
        var container = document.getElementById(this.singleAlignment);
        if (!container) {
            console.error('Single alignment container not found:', this.singleAlignment);
            return;
        }
        
        var html = '<div class="single-alignment">';
        
        if (!hit) {
            html += '<div class="alert alert-info"><h4>Select an Alignment</h4><p>Click on a hit in the table above to view detailed alignment information.</p></div>';
        } else {
            html += '<h4><i class="fa fa-align-justify"></i> Alignment Details</h4>';
            html += '<div class="hit-details panel panel-info">';
            html += '<div class="panel-heading">';
            html += '<h5>' + hit.def + '</h5>';
            html += '</div>';
            html += '<div class="panel-body">';
            html += '<p><strong>Accession:</strong> <code>' + hit.accession + '</code></p>';
            html += '<p><strong>Length:</strong> ' + hit.len + ' bp</p>';
            html += '</div>';
            html += '</div>';
            
            if (hit.hsps && hit.hsps.length > 0) {
                html += '<div class="hsps">';
                hit.hsps.forEach(function(hsp, index) {
                    html += '<div class="hsp-detail panel panel-default">';
                    html += '<div class="panel-heading">';
                    html += '<h6>HSP ' + (index + 1) + '</h6>';
                    html += '</div>';
                    html += '<div class="panel-body">';
                    html += '<div class="hsp-stats row">';
                    html += '<div class="col-md-3"><strong>Score:</strong> ' + hsp.score + '</div>';
                    html += '<div class="col-md-3"><strong>E-value:</strong> ' + hsp.evalue + '</div>';
                    html += '<div class="col-md-3"><strong>Identity:</strong> ' + hsp.identity + '</div>';
                    html += '<div class="col-md-3"><strong>Gaps:</strong> ' + hsp.gaps + '</div>';
                    html += '</div>';
                    html += '<div class="alignment-display">';
                    html += '<pre class="alignment-text">';
                    html += 'Query: ' + hsp.queryFrom + ' ' + hsp.qseq.substring(0, 60) + (hsp.qseq.length > 60 ? '...' : '') + ' ' + hsp.queryTo + '\n';
                    html += '       ' + ' '.repeat(hsp.queryFrom.length) + ' ' + (hsp.midline ? hsp.midline.substring(0, 60) : '') + '\n';
                    html += 'Sbjct: ' + hsp.hitFrom + ' ' + hsp.hseq.substring(0, 60) + (hsp.hseq.length > 60 ? '...' : '') + ' ' + hsp.hitTo;
                    html += '</pre>';
                    html += '</div>';
                    html += '</div>';
                    html += '</div>';
                });
                html += '</div>';
            }
        }
        
        html += '</div>';
        container.innerHTML = html;
        console.log('Single alignment rendered');
    };
    
    BlasterJS.prototype.showError = function(message) {
        var containers = [this.multipleAlignments, this.alignmentsTable, this.singleAlignment];
        
        containers.forEach(function(containerId) {
            if (containerId) {
                var container = document.getElementById(containerId);
                if (container) {
                    container.innerHTML = '<div class="alert alert-danger">' +
                        '<h4><i class="fa fa-exclamation-triangle"></i> Visualization Error</h4>' +
                        '<p>' + message + '</p>' +
                        '<p><small>Please check that your BLAST search completed successfully and generated valid XML output.</small></p>' +
                        '</div>';
                }
            }
        });
        
        if (this.callback) {
            this.callback({ error: message });
        }
    };
    
    // Export BlasterJS to global scope
    global.BlasterJS = BlasterJS;
    
})(typeof window !== 'undefined' ? window : this);

// Gene info popup functionality
function showGeneInfo(geneId) {
    console.log('Fetching gene info for:', geneId);
    
    fetch('/gene_info/' + encodeURIComponent(geneId))
        .then(function(response) {
            if (!response.ok) {
                throw new Error('Network response was not ok');
            }
            return response.json();
        })
        .then(function(data) {
            if (data.success) {
                displayGeneInfoModal(data.gene);
            } else {
                alert('Gene information not found: ' + data.message);
            }
        })
        .catch(function(error) {
            console.error('Error fetching gene info:', error);
            alert('Error fetching gene information: ' + error.message);
        });
}

function displayGeneInfoModal(gene) {
    var modalHtml = '<div class="modal fade" id="geneInfoModal" tabindex="-1" role="dialog">' +
        '<div class="modal-dialog modal-lg" role="document">' +
        '<div class="modal-content">' +
        '<div class="modal-header">' +
        '<button type="button" class="close" data-dismiss="modal" aria-label="Close">' +
        '<span aria-hidden="true">&times;</span>' +
        '</button>' +
        '<h4 class="modal-title"><i class="fa fa-dna"></i> Gene Information</h4>' +
        '</div>' +
        '<div class="modal-body">' +
        '<div class="gene-info">' +
        '<div class="row">' +
        '<div class="col-md-6">' +
        '<h5><strong>' + gene.name + '</strong></h5>' +
        '<p><strong>Gene ID:</strong> <code>' + gene.id + '</code></p>' +
        '<p><strong>Description:</strong> ' + gene.description + '</p>' +
        '</div>' +
        '<div class="col-md-6">' +
        '<p><strong>Position:</strong> ' + gene.start + ' - ' + gene.end + ' (' + gene.strand + ' strand)</p>' +
        '<p><strong>Biotype:</strong> <span class="label label-info">' + gene.biotype + '</span></p>' +
        '<p><strong>Organism:</strong> <em>' + gene.organism + '</em></p>' +
        '</div>' +
        '</div>' +
        '</div>' +
        '</div>' +
        '<div class="modal-footer">' +
        '<button type="button" class="btn btn-default" data-dismiss="modal">Close</button>' +
        '</div>' +
        '</div>' +
        '</div>' +
        '</div>';
    
    // Remove existing modal if present
    var existingModal = document.getElementById('geneInfoModal');
    if (existingModal) {
        existingModal.remove();
    }
    
    // Add modal to body
    document.body.insertAdjacentHTML('beforeend', modalHtml);
    
    // Show modal using jQuery
    $('#geneInfoModal').modal('show');
}
