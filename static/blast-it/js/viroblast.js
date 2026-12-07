// ViroBlast JavaScript functions

// Database configuration for dynamic updates
var dblib = {};

function changeDBList(program, dbListElement, dbString) {
    // Clear existing options
    dbListElement.innerHTML = '';
    
    if (dbString) {
        var databases = dbString.split(',');
        for (var i = 0; i < databases.length; i++) {
            var option = document.createElement('option');
            option.value = databases[i];
            option.text = databases[i];
            dbListElement.appendChild(option);
        }
    }
}

function changeParameters(program, containerId) {
    var container = document.getElementById(containerId);
    if (!container) return;
    
    var html = '';
    
    // Add program-specific parameters
    switch(program) {
        case 'blastn':
            html = `
                <p>Word size: <input type="text" name="word_size" value="11" size="5"></p>
                <p>Expect value: <input type="text" name="evalue" value="10" size="10"></p>
                <p>Gap costs: <select name="gapopen">
                    <option value="5">Existence: 5 Extension: 2</option>
                    <option value="2">Existence: 2 Extension: 2</option>
                    <option value="1">Existence: 1 Extension: 2</option>
                </select></p>
                <p>Match/Mismatch scores: <select name="reward">
                    <option value="2,-3">2,-3</option>
                    <option value="1,-2">1,-2</option>
                    <option value="1,-3">1,-3</option>
                    <option value="1,-4">1,-4</option>
                    <option value="2,-7">2,-7</option>
                    <option value="4,-5">4,-5</option>
                </select></p>
            `;
            break;
        case 'blastp':
        case 'blastx':
            html = `
                <p>Word size: <input type="text" name="word_size" value="3" size="5"></p>
                <p>Expect value: <input type="text" name="evalue" value="10" size="10"></p>
                <p>Matrix: <select name="matrix">
                    <option value="BLOSUM62" selected>BLOSUM62</option>
                    <option value="BLOSUM45">BLOSUM45</option>
                    <option value="BLOSUM80">BLOSUM80</option>
                    <option value="PAM30">PAM30</option>
                    <option value="PAM70">PAM70</option>
                </select></p>
                <p>Gap costs: <select name="gapopen">
                    <option value="11,1" selected>Existence: 11 Extension: 1</option>
                    <option value="10,1">Existence: 10 Extension: 1</option>
                    <option value="9,2">Existence: 9 Extension: 2</option>
                    <option value="8,2">Existence: 8 Extension: 2</option>
                    <option value="7,2">Existence: 7 Extension: 2</option>
                    <option value="6,2">Existence: 6 Extension: 2</option>
                </select></p>
            `;
            break;
        case 'tblastn':
        case 'tblastx':
            html = `
                <p>Word size: <input type="text" name="word_size" value="3" size="5"></p>
                <p>Expect value: <input type="text" name="evalue" value="10" size="10"></p>
                <p>Matrix: <select name="matrix">
                    <option value="BLOSUM62" selected>BLOSUM62</option>
                    <option value="BLOSUM45">BLOSUM45</option>
                    <option value="BLOSUM80">BLOSUM80</option>
                    <option value="PAM30">PAM30</option>
                    <option value="PAM70">PAM70</option>
                </select></p>
            `;
            break;
    }
    
    container.innerHTML = html;
}

function checkform(form, searchType) {
    var querySeq = form.querySeq.value.trim();
    var queryFile = form.queryfile.value;
    var databases = form['patientIDarray[]'];
    var hasSelectedDB = false;
    
    // Check if sequence is provided
    if (!querySeq && !queryFile) {
        alert('Please enter your query sequence or upload your FASTA sequence file.');
        return false;
    }
    
    // Basic FASTA format validation
    if (querySeq && !querySeq.includes('>')) {
        alert('Please ensure your sequence is in FASTA format (should start with >).');
        return false;
    }
    
    // Check if databases are selected
    if (databases) {
        if (databases.length) {
            for (var i = 0; i < databases.length; i++) {
                if (databases[i].selected) {
                    hasSelectedDB = true;
                    break;
                }
            }
        } else if (databases.selected) {
            hasSelectedDB = true;
        }
    }
    
    if (!hasSelectedDB) {
        alert('Please choose database(s) to BLAST against.');
        return false;
    }
    
    // Set search type
    var searchTypeInput = document.createElement('input');
    searchTypeInput.type = 'hidden';
    searchTypeInput.name = 'searchType';
    searchTypeInput.value = searchType;
    form.appendChild(searchTypeInput);
    
    return true;
}

// Initialize page when loaded
function initializePage() {
    var programNode = document.getElementById("programList");
    var dbListNode = document.getElementById("dbList");
    
    if (programNode && dbListNode && typeof dblib !== 'undefined') {
        changeDBList(programNode.value, dbListNode, dblib[programNode.value]);
        changeParameters(programNode.value, 'adv_parameters');
    }
}

// Auto-refresh functionality for waiting page
function startAutoRefresh(jobId, interval) {
    interval = interval || 10000; // Default 10 seconds
    
    setTimeout(function() {
        window.location.href = '/result/' + jobId;
    }, interval);
}

// Status checking for AJAX updates
function checkJobStatus(jobId, callback) {
    fetch('/check_status/' + jobId)
        .then(response => response.json())
        .then(data => {
            if (callback) callback(data);
        })
        .catch(error => {
            console.log('Status check failed:', error);
            if (callback) callback({status: 'error', message: 'Connection failed'});
        });
}

// Progress indicator animation
function animateProgress(elementId) {
    var element = document.getElementById(elementId);
    if (!element) return;
    
    var dots = 0;
    setInterval(function() {
        dots = (dots + 1) % 4;
        var dotString = '';
        for (var i = 0; i < dots; i++) {
            dotString += '.';
        }
        element.innerHTML = 'Processing' + dotString;
    }, 500);
}

// Form validation helpers
function validateFastaSequence(sequence) {
    if (!sequence || sequence.trim() === '') {
        return false;
    }
    
    // Check for FASTA header
    if (!sequence.includes('>')) {
        return false;
    }
    
    // Basic validation - should have header and sequence
    var lines = sequence.split('\n');
    var hasHeader = false;
    var hasSequence = false;
    
    for (var i = 0; i < lines.length; i++) {
        var line = lines[i].trim();
        if (line.startsWith('>')) {
            hasHeader = true;
        } else if (line.length > 0 && hasHeader) {
            hasSequence = true;
            break;
        }
    }
    
    return hasHeader && hasSequence;
}

function validateFileUpload(fileInput) {
    if (!fileInput.files || fileInput.files.length === 0) {
        return true; // No file is okay
    }
    
    var file = fileInput.files[0];
    var maxSize = 16 * 1024 * 1024; // 16MB
    
    if (file.size > maxSize) {
        alert('File size must be less than 16MB');
        return false;
    }
    
    var allowedTypes = ['.fasta', '.fa', '.txt', '.seq'];
    var fileName = file.name.toLowerCase();
    var isValidType = allowedTypes.some(function(type) {
        return fileName.endsWith(type);
    });
    
    if (!isValidType) {
        alert('Please upload a FASTA file (.fasta, .fa, .txt, or .seq)');
        return false;
    }
    
    return true;
}

// Event listeners
document.addEventListener('DOMContentLoaded', function() {
    initializePage();
    
    // Add file validation to file inputs
    var fileInputs = document.querySelectorAll('input[type="file"]');
    fileInputs.forEach(function(input) {
        input.addEventListener('change', function() {
            validateFileUpload(this);
        });
    });
});

// Export functions for global access
window.changeDBList = changeDBList;
window.changeParameters = changeParameters;
window.checkform = checkform;
window.startAutoRefresh = startAutoRefresh;
window.checkJobStatus = checkJobStatus;
window.animateProgress = animateProgress;
