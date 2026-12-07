/*
 * BLAST-IT JavaScript
 * Main application JavaScript for BLAST-IT Flask application
 */

// Global application object
var BlastIt = {
    init: function() {
        this.setupEventHandlers();
        this.initializeComponents();
    },
    
    setupEventHandlers: function() {
        // Form validation and loading states
        var form = document.getElementById('blastForm');
        if (form) {
            form.addEventListener('submit', function(e) {
                if (!BlastIt.validateForm()) {
                    e.preventDefault();
                    return;
                }
                
                // Add loading state to submit button
                var submitBtn = form.querySelector('button[type="submit"]');
                if (submitBtn) {
                    submitBtn.classList.add('loading');
                    submitBtn.textContent = 'Running BLAST...';
                    submitBtn.disabled = true;
                }
            });
        }
        
        // Program change handler for dynamic database updates
        var programSelect = document.getElementById('program');
        if (programSelect) {
            programSelect.addEventListener('change', this.updateDatabaseList.bind(this));
        }
    },
    
    initializeComponents: function() {
        // Initialize tooltips if Bootstrap is available
        if (typeof $ !== 'undefined' && $.fn.tooltip) {
            $('[data-toggle="tooltip"]').tooltip();
        }
        
        // Initialize file upload feedback
        this.setupFileUpload();
    },
    
    setupFileUpload: function() {
        var fileInput = document.querySelector('.file-upload-input');
        var fileLabel = document.querySelector('.file-upload-label span');
        
        if (fileInput && fileLabel) {
            fileInput.addEventListener('change', function() {
                if (this.files && this.files[0]) {
                    fileLabel.textContent = 'File selected: ' + this.files[0].name;
                    fileLabel.parentElement.classList.add('file-selected');
                } else {
                    fileLabel.textContent = 'Click to upload or drag and drop';
                    fileLabel.parentElement.classList.remove('file-selected');
                }
            });
        }
    },
    
    validateForm: function() {
        var form = document.getElementById('blastForm');
        if (!form) return true;
        
        var querySeq = form.querySeq.value.trim();
        var queryFile = form.queryfile.value;
        var selectedDbs = Array.from(form.querySelectorAll('#dbList option:checked'));
        
        // Check if sequence is provided
        if (!querySeq && !queryFile) {
            this.showAlert('Please enter your query sequence or upload your FASTA sequence file.', 'warning');
            return false;
        }
        
        // Basic FASTA format validation
        if (querySeq && !querySeq.includes('>')) {
            this.showAlert('Please ensure your sequence is in FASTA format (should start with >).', 'warning');
            return false;
        }
        
        // Check if databases are selected
        if (selectedDbs.length === 0) {
            this.showAlert('Please select at least one database to search against.', 'warning');
            return false;
        }
        
        return true;
    },
    
    updateDatabaseList: function() {
        var programSelect = document.getElementById('program');
        var dbList = document.getElementById('dbList');
        
        if (!programSelect || !dbList) return;
        
        var selectedProgram = programSelect.value;
        var options = dbList.querySelectorAll('option');
        
        // Hide all options first
        for (var i = 0; i < options.length; i++) {
            options[i].style.display = 'none';
            options[i].selected = false;
        }
        
        // Show relevant options based on program
        var relevantOptions = dbList.querySelectorAll('option[data-program="' + selectedProgram + '"]');
        for (var i = 0; i < relevantOptions.length; i++) {
            relevantOptions[i].style.display = 'block';
        }
        
        // Auto-select first available option
        if (relevantOptions.length > 0) {
            relevantOptions[0].selected = true;
        }
    },
    
    showAlert: function(message, type) {
        type = type || 'info';
        
        // Create alert element
        var alert = document.createElement('div');
        alert.className = 'alert alert-' + type + ' alert-dismissible fade in';
        alert.innerHTML = '<button type="button" class="close" data-dismiss="alert">&times;</button>' + message;
        
        // Insert at top of main content
        var mainContent = document.querySelector('.container');
        if (mainContent) {
            mainContent.insertBefore(alert, mainContent.firstChild);
            
            // Auto-dismiss after 5 seconds
            setTimeout(function() {
                if (alert.parentNode) {
                    alert.parentNode.removeChild(alert);
                }
            }, 5000);
        } else {
            alert(message);
        }
    },
    
    // Enhanced form interactions
    addFormAnimations: function() {
        // Add focus animations to form inputs
        var inputs = document.querySelectorAll('.form-control');
        for (var i = 0; i < inputs.length; i++) {
            inputs[i].addEventListener('focus', function() {
                this.parentElement.classList.add('focused');
            });
            
            inputs[i].addEventListener('blur', function() {
                if (!this.value) {
                    this.parentElement.classList.remove('focused');
                }
            });
        }
    },
    
    // Utility functions
    utils: {
        formatFileSize: function(bytes) {
            if (bytes === 0) return '0 Bytes';
            var k = 1024;
            var sizes = ['Bytes', 'KB', 'MB', 'GB'];
            var i = Math.floor(Math.log(bytes) / Math.log(k));
            return parseFloat((bytes / Math.pow(k, i)).toFixed(2)) + ' ' + sizes[i];
        },
        
        escapeHtml: function(text) {
            var map = {
                '&': '&amp;',
                '<': '&lt;',
                '>': '&gt;',
                '"': '&quot;',
                "'": '&#039;'
            };
            return text.replace(/[&<>"']/g, function(m) { return map[m]; });
        },
        
        addLoadingSpinner: function(element) {
            element.classList.add('loading');
            element.disabled = true;
        },
        
        removeLoadingSpinner: function(element) {
            element.classList.remove('loading');
            element.disabled = false;
        }
    }
};

// Initialize when DOM is ready
document.addEventListener('DOMContentLoaded', function() {
    BlastIt.init();
    BlastIt.addFormAnimations();
    
    // Add stagger animation to cards
    var cards = document.querySelectorAll('.blast-card');
    for (var i = 0; i < cards.length; i++) {
        cards[i].style.animationDelay = (i * 0.1) + 's';
        cards[i].classList.add('fade-in');
    }
});

// Export for global access
window.BlastIt = BlastIt;
