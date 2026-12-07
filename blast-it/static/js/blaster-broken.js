/*
 * BlasterJS - BLAST Visualization Library
 * Enhanced implementation for BLAST-IT application
 */

// BlasterJS implementation for demonstration
(function(global) {
    'use strict';
    
    function BlasterJS(options) {
        this.options = options || {};
        this.multipleAlignments = options.multipleAlignments;
        this.alignmentsTable = options.alignmentsTable;
        this.singleAlignment = options.singleAlignment;
        this.callback = options.callback;
        this.xmlData = options.string || '';
        
        this.init();
    }
    
    BlasterJS.prototype.init = function() {
        if (this.xmlData) {
            this.parseXML();
        } else if (this.options.input) {
            this.setupFileInput();
        }
    };
    
    BlasterJS.prototype.setupFileInput = function() {
        var self = this;
        var fileInput = document.getElementById(this.options.input);
        
        if (fileInput) {
            fileInput.addEventListener('change', function(e) {
                var file = e.target.files[0];
                if (file) {
                    var reader = new FileReader();
                    reader.onload = function(e) {
                        self.xmlData = e.target.result;
                        self.parseXML();
                    };
                    reader.readAsText(file);
                }
            });
        }
    };
    
    BlasterJS.prototype.parseXML = function() {
        try {
            console.log('BlasterJS: Starting XML parsing...');
            console.log('XML data length:', this.xmlData.length);
            console.log('XML data preview:', this.xmlData.substring(0, 200));
            
            var parser = new DOMParser();
            var xmlDoc = parser.parseFromString(this.xmlData, "text/xml");
            
            // Check for parsing errors
            var parserError = xmlDoc.getElementsByTagName("parsererror");
            if (parserError.length > 0) {
                console.error('XML Parser Error:', parserError[0].textContent);
                throw new Error("XML parsing error: " + parserError[0].textContent);
            }
            
            // Check if we have a valid BlastOutput root element
            var blastOutput = xmlDoc.getElementsByTagName("BlastOutput")[0];
            if (!blastOutput) {
                console.error('No BlastOutput element found in XML');
                throw new Error("Invalid BLAST XML format: No BlastOutput element found");
            }
            
            console.log('BlasterJS: XML parsed successfully, rendering visualization...');
            this.renderVisualization(xmlDoc);
        } catch (error) {
            console.error('BlasterJS parsing error:', error);
            console.error('Error details:', error.message);
            this.showError('Error parsing BLAST XML data: ' + error.message);
        }
    };
    
    BlasterJS.prototype.renderVisualization = function(xmlDoc) {
        // Extract BLAST data
        var hits = this.extractHits(xmlDoc);
        console.log('Extracted hits:', hits.length);
        
        // Render multiple alignments view
        if (this.multipleAlignments) {
            this.renderMultipleAlignments(hits);
        }
        
        // Render alignments table
        if (this.alignmentsTable) {
            this.renderAlignmentsTable(hits);
        }
        
        // Render single alignment view
        if (this.singleAlignment) {
            this.renderSingleAlignment(hits[0] || null);
        }
    };
    
    BlasterJS.prototype.extractHits = function(xmlDoc) {
        var hits = [];
        var hitElements = xmlDoc.getElementsByTagName('Hit');
        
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
        return element ? element.textContent : '';
    };
    
    BlasterJS.prototype.renderMultipleAlignments = function(hits) {
        var container = document.getElementById(this.multipleAlignments);
        if (!container) return;
        
        var html = '<div class="blast-alignments">';
        
        if (hits.length === 0) {
            html += '<div class="alert alert-info">No alignments found</div>';
        } else {
            html += '<h4>Multiple Alignments (' + hits.length + ' hits)</h4>';
            
            hits.forEach(function(hit, index) {
                html += '<div class="alignment-hit" data-hit-index="' + index + '">';
                html += '<div class="hit-header">';
                html += '<h5><strong>' + hit.def + '</strong></h5>';
                html += '<p><small>Accession: ' + hit.accession + ' | Length: ' + hit.len + '</small></p>';
                html += '</div>';
                
                if (hit.hsps && hit.hsps.length > 0) {
                    var bestHsp = hit.hsps[0];
                    html += '<div class="hit-summary">';
                    html += '<div class="row">';
                    html += '<div class="col-md-3"><strong>Score:</strong> ' + bestHsp.score + '</div>';
                    html += '<div class="col-md-3"><strong>E-value:</strong> ' + bestHsp.evalue + '</div>';
                    html += '<div class="col-md-3"><strong>Identity:</strong> ' + bestHsp.identity + '</div>';
                    html += '<div class="col-md-3"><strong>Gaps:</strong> ' + bestHsp.gaps + '</div>';
                    html += '</div>';
                    html += '</div>';
                }
                
                html += '</div>';
            });
        }
        
        html += '</div>';
        container.innerHTML = html;
    };
    
    BlasterJS.prototype.renderAlignmentsTable = function(hits) {
        var container = document.getElementById(this.alignmentsTable);
        if (!container) return;
        
        var html = '<div class="blast-table">';
        
        if (hits.length === 0) {
            html += '<div class="alert alert-info">No alignments found</div>';
        } else {
            html += '<h4>Alignments Table (' + hits.length + ' hits)</h4>';
            html += '<div class="table-responsive">';
            html += '<table class="table table-striped table-hover">';
            html += '<thead><tr>';
            html += '<th>Hit ID</th><th>Description</th><th>Score</th><th>E-value</th><th>Identity</th><th>Length</th><th>Gene Info</th>';
            html += '</tr></thead><tbody>';
            
            hits.forEach(function(hit) {
                if (hit.hsps && hit.hsps.length > 0) {
                    var bestHsp = hit.hsps[0];
                    html += '<tr>';
                    html += '<td><a href="#" class="hit-link" data-hit-id="' + hit.id + '">' + hit.id + '</a></td>';
                    html += '<td>' + hit.def + '</td>';
                    html += '<td>' + bestHsp.score + '</td>';
                    html += '<td>' + bestHsp.evalue + '</td>';
                    html += '<td>' + bestHsp.identity + '</td>';
                    html += '<td>' + hit.len + '</td>';
                    html += '<td><button class="btn btn-sm btn-info gene-info-btn" data-gene-id="' + hit.id + '">Gene Details</button></td>';
                    html += '</tr>';
                }
            });
            
            html += '</tbody></table>';
            html += '</div>';
        }
        
        html += '</div>';
        container.innerHTML = html;
        
        // Add event listeners for gene info buttons
        var geneInfoBtns = container.querySelectorAll('.gene-info-btn');
        geneInfoBtns.forEach(function(btn) {
            btn.addEventListener('click', function() {
                var geneId = this.getAttribute('data-gene-id');
                showGeneInfo(geneId);
            });
        });
    };
    
    BlasterJS.prototype.renderSingleAlignment = function(hit) {
        var container = document.getElementById(this.singleAlignment);
        if (!container) return;
        
        var html = '<div class="single-alignment">';
        
        if (!hit) {
            html += '<div class="alert alert-info">Select an alignment from the table to view details</div>';
        } else {
            html += '<h4>Alignment Details</h4>';
            html += '<div class="hit-details">';
            html += '<h5>' + hit.def + '</h5>';
            html += '<p><strong>Accession:</strong> ' + hit.accession + '</p>';
            html += '<p><strong>Length:</strong> ' + hit.len + '</p>';
            html += '</div>';
            
            if (hit.hsps && hit.hsps.length > 0) {
                html += '<div class="hsps">';
                hit.hsps.forEach(function(hsp, index) {
                    html += '<div class="hsp-detail">';
                    html += '<h6>HSP ' + (index + 1) + '</h6>';
                    html += '<div class="hsp-stats">';
                    html += '<div class="row">';
                    html += '<div class="col-md-3"><strong>Score:</strong> ' + hsp.score + '</div>';
                    html += '<div class="col-md-3"><strong>E-value:</strong> ' + hsp.evalue + '</div>';
                    html += '<div class="col-md-3"><strong>Identity:</strong> ' + hsp.identity + '</div>';
                    html += '<div class="col-md-3"><strong>Gaps:</strong> ' + hsp.gaps + '</div>';
                    html += '</div>';
                    html += '</div>';
                    html += '<div class="alignment-display">';
                    html += '<pre class="alignment-text">';
                    html += 'Query: ' + hsp.queryFrom + ' ' + hsp.qseq + ' ' + hsp.queryTo + '\n';
                    html += '       ' + ' '.repeat(hsp.queryFrom.length) + ' ' + (hsp.midline || '') + '\n';
                    html += 'Sbjct: ' + hsp.hitFrom + ' ' + hsp.hseq + ' ' + hsp.hitTo;
                    html += '</pre>';
                    html += '</div>';
                    html += '</div>';
                });
                html += '</div>';
            }
        }
        
        html += '</div>';
        container.innerHTML = html;
    };
    
    BlasterJS.prototype.showError = function(message) {
        var containers = [this.multipleAlignments, this.alignmentsTable, this.singleAlignment];
        
        containers.forEach(function(containerId) {
            if (containerId) {
                var container = document.getElementById(containerId);
                if (container) {
                    container.innerHTML = '<div class="alert alert-danger">' +
                        '<h4><i class="fa fa-exclamation-triangle"></i> Parsing Error</h4>' +
                        '<p>' + message + '</p>' +
                        '<p><small>Please check that your BLAST search completed successfully and generated valid XML output.</small></p>' +
                        '</div>';
                }
            }
        });
        
        // Also call callback if provided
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
            alert('Error fetching gene information');
        });
}

function displayGeneInfoModal(gene) {
    var modalHtml = '<div class="modal fade" id="geneInfoModal" tabindex="-1" role="dialog">' +
        '<div class="modal-dialog" role="document">' +
        '<div class="modal-content">' +
        '<div class="modal-header">' +
        '<button type="button" class="close" data-dismiss="modal">&times;</button>' +
        '<h4 class="modal-title">Gene Information</h4>' +
        '</div>' +
        '<div class="modal-body">' +
        '<div class="gene-info">' +
        '<h5>' + gene.name + '</h5>' +
        '<p><strong>ID:</strong> ' + gene.id + '</p>' +
        '<p><strong>Description:</strong> ' + gene.description + '</p>' +
        '<p><strong>Position:</strong> ' + gene.start + ' - ' + gene.end + ' (' + gene.strand + ')</p>' +
        '<p><strong>Biotype:</strong> ' + gene.biotype + '</p>' +
        '<p><strong>Organism:</strong> ' + gene.organism + '</p>' +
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
    
    // Show modal
    $('#geneInfoModal').modal('show');
}
