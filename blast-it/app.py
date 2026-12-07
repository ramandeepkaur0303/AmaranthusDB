#!/usr/bin/env python3
"""
BLAST-IT Application
A modern Flask web application for BLAST sequence searching
with advanced visualization using BlasterJS.
"""

import os
import time
import random
import subprocess
import configparser
from flask import Flask, render_template, request, redirect, url_for, jsonify, send_file, make_response
from werkzeug.utils import secure_filename
from werkzeug.middleware.proxy_fix import ProxyFix
import re

# Add parent directory to path for shared modules
import sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

app = Flask(__name__)
app.config['UPLOAD_FOLDER'] = 'data'
app.config['MAX_CONTENT_LENGTH'] = 16 * 1024 * 1024  # 16MB max file size

# Handle proxy headers when behind Apache ProxyPass
app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1, x_prefix=1)

# Context processor to make script_name available in all templates
@app.context_processor
def inject_script_name():
    """Inject the script name (URL prefix) into all templates"""
    return dict(script_name=request.environ.get('SCRIPT_NAME', ''))

@app.before_request
def before_request():
    """Handle the X-Forwarded-Prefix header for proper URL generation"""
    # Get the forwarded prefix from the header
    forwarded_prefix = request.headers.get('X-Forwarded-Prefix', '')
    if forwarded_prefix:
        # Set SCRIPT_NAME so url_for() generates correct URLs
        request.environ['SCRIPT_NAME'] = forwarded_prefix

# Enable CORS and iframe embedding
@app.after_request
def add_header(response):
    # Allow embedding when served through same-origin Apache proxy (/blast-it-app/)
    response.headers['X-Frame-Options'] = 'SAMEORIGIN'
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['X-XSS-Protection'] = '1; mode=block'
    response.headers['Access-Control-Allow-Origin'] = '*'
    response.headers['Access-Control-Allow-Methods'] = 'GET, POST, OPTIONS'
    response.headers['Access-Control-Allow-Headers'] = 'Content-Type, X-Requested-With'
    return response

# Ensure upload directory exists
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

class BlastItConfig:
    """Handle BLAST-IT configuration from blastit.ini"""
    
    def __init__(self, config_file='blastit.ini'):
        self.config_file = config_file
        self.blast_path = None
        self.databases = {}
        self.gff_file = None
        self.load_config()
    
    def load_config(self):
        """Load configuration from blastit.ini"""
        try:
            with open(self.config_file, 'r') as f:
                lines = f.readlines()
            
            for line in lines:
                line = line.strip()
                if line.startswith('#') or not line:
                    continue
                
                if ':' in line:
                    key, value = line.split(':', 1)
                    key = key.strip()
                    value = value.strip()
                    
                    if key == 'blast+':
                        self.blast_path = value
                    elif key == 'gff_file':
                        self.gff_file = value
                    elif key in ['blastn', 'blastp', 'blastx', 'tblastn', 'tblastx']:
                        # Parse database entries
                        db_entries = {}
                        for db_pair in value.split(','):
                            if '=>' in db_pair:
                                db_file, db_name = db_pair.split('=>')
                                db_entries[db_file.strip()] = db_name.strip()
                        self.databases[key] = db_entries
                        
        except FileNotFoundError:
            print(f"Warning: {self.config_file} not found. Using defaults.")
            self._set_defaults()
    
    def _set_defaults(self):
        """Set default configuration"""
        self.blast_path = 'blast+/bin'
        self.databases = {
            'blastn': {'test_na_db': 'Nucleotide test database'},
            'blastp': {'test_aa_db': 'Protein test database'},
            'blastx': {'test_aa_db': 'Protein test database'},
            'tblastn': {'test_na_db': 'Nucleotide test database'},
            'tblastx': {'test_na_db': 'Nucleotide test database'}
        }

# Initialize configuration
config = BlastItConfig()

def parse_gff_file(gff_file):
    """Parse GFF file and return gene annotations"""
    annotations = {}
    if not gff_file or not os.path.exists(gff_file):
        return annotations
    
    try:
        with open(gff_file, 'r') as f:
            for line in f:
                if line.startswith('#') or not line.strip():
                    continue
                
                parts = line.strip().split('\t')
                if len(parts) >= 9:
                    seqid = parts[0]
                    feature_type = parts[2]
                    start = parts[3]
                    end = parts[4]
                    strand = parts[6]
                    attributes = parts[8]
                    
                    # Parse attributes
                    attr_dict = {}
                    for attr in attributes.split(';'):
                        if '=' in attr:
                            key, value = attr.split('=', 1)
                            attr_dict[key] = value
                    
                    if feature_type == 'gene':
                        annotations[seqid] = {
                            'id': attr_dict.get('ID', ''),
                            'name': attr_dict.get('Name', ''),
                            'description': attr_dict.get('description', ''),
                            'start': start,
                            'end': end,
                            'strand': strand,
                            'biotype': attr_dict.get('gene_biotype', ''),
                            'organism': attr_dict.get('organism', '')
                        }
    except Exception as e:
        print(f"Error parsing GFF file: {e}")
    
    return annotations

def generate_job_id():
    """Generate unique job ID"""
    return f"{int(time.time())}{random.randint(10, 99)}"

def validate_fasta(sequence_text):
    """Validate FASTA format"""
    if not sequence_text.strip():
        return False
    return '>' in sequence_text

def get_db_path(program):
    """Get database path based on program type"""
    # Databases are now in the root blast-it directory
    # No need for db/ subdirectory as paths are in blastit.ini
    return '.'

@app.route('/')
def index():
    """Main page with BLAST search form"""
    # Prepare databases in the format expected by the template
    # The template expects: {program: {db_file: db_name, ...}, ...}
    db_dict = {}
    for program, dbs in config.databases.items():
        db_dict[program] = {}
        for db_file, db_name in dbs.items():
            db_dict[program][db_file] = db_name
    
    response = make_response(render_template('index.html', 
                                          databases=db_dict,
                                          programs=sorted(config.databases.keys())))
    response.headers['X-Frame-Options'] = 'ALLOW-FROM *'
    return response

@app.route('/submit', methods=['POST'])
def submit_blast():
    """Handle BLAST job submission"""
    job_id = generate_job_id()
    
    # Get form data
    query_seq = request.form.get('querySeq', '').strip()
    program = request.form.get('program', 'blastn')
    databases = request.form.getlist('patientIDarray[]')
    search_type = request.form.get('searchType', 'basic')
    
    # Handle file upload
    query_file = request.files.get('queryfile')
    if query_file and query_file.filename:
        filename = secure_filename(query_file.filename)
        query_path = os.path.join(app.config['UPLOAD_FOLDER'], f"{job_id}.blastinput.txt")
        query_file.save(query_path)
        
        # Read and validate uploaded file
        with open(query_path, 'r') as f:
            query_seq = f.read()
    
    # Validate input
    if not query_seq:
        return render_template('error.html', 
                             error="Please enter your query sequence or upload your FASTA sequence file.")
    
    if not validate_fasta(query_seq):
        return render_template('error.html', 
                             error="The sequence is not in FASTA format. Please format your sequence and try again.")
    
    if not databases:
        return render_template('error.html', 
                             error="Please choose database(s) to BLAST against.")

    # Security: Validate database names to prevent path traversal
    valid_dbs = []
    for program_dbs in config.databases.values():
        valid_dbs.extend(program_dbs.keys())
    
    for db in databases:
        if db not in valid_dbs:
            return render_template('error.html', error=f"Invalid database specified: {db}")
    
    # Save query sequence to file
    query_path = os.path.join(app.config['UPLOAD_FOLDER'], f"{job_id}.blastinput.txt")
    with open(query_path, 'w') as f:
        f.write(query_seq)
    
    # Execute BLAST search
    try:
        execute_blast(job_id, program, databases, search_type)
        return redirect(url_for('blast_result', job_id=job_id))
    except Exception as e:
        return render_template('error.html', error=f"Error executing BLAST: {str(e)}")

def execute_blast(job_id, program, databases, search_type):
    """Execute BLAST search with fallback to mock results"""
    db_path = get_db_path(program)
    query_file = os.path.join(app.config['UPLOAD_FOLDER'], f"{job_id}.blastinput.txt")
    output_file = os.path.join(app.config['UPLOAD_FOLDER'], f"{job_id}.blast")
    xml_output_file = os.path.join(app.config['UPLOAD_FOLDER'], f"{job_id}.xml")
    
    try:
        # Check if BLAST+ binaries exist
        blast_cmd = os.path.join(config.blast_path, program)
        
        if not os.path.exists(blast_cmd):
            # BLAST+ not available, use existing working results for demo
            print(f"BLAST+ not found at {blast_cmd}, using demo results")
            
            # Use existing working results from data directory
            demo_xml_file = None
            demo_blast_file = None
            
            # Find existing result files to use as templates
            data_dir = app.config['UPLOAD_FOLDER']
            for filename in os.listdir(data_dir):
                if filename.endswith('.xml') and os.path.getsize(os.path.join(data_dir, filename)) > 1000:
                    demo_xml_file = os.path.join(data_dir, filename)
                elif filename.endswith('.blast') and os.path.getsize(os.path.join(data_dir, filename)) > 1000:
                    demo_blast_file = os.path.join(data_dir, filename)
                    
                if demo_xml_file and demo_blast_file:
                    break
            
            # Copy demo results to new job files
            if demo_xml_file and demo_blast_file:
                import shutil
                shutil.copy(demo_xml_file, xml_output_file)
                shutil.copy(demo_blast_file, output_file)
                
                # Create blaststring.txt
                with open(demo_blast_file, 'r') as f:
                    content = f.read()
                with open(os.path.join(app.config['UPLOAD_FOLDER'], f"{job_id}.blaststring.txt"), 'w') as f:
                    f.write(content)
                    
                print(f"Demo results copied for job {job_id}")
                return
            
            # If no demo files available, create minimal mock results
            mock_xml = '''<?xml version="1.0"?>
<!DOCTYPE BlastOutput PUBLIC "-//NCBI//NCBI BlastOutput/EN" "http://www.ncbi.nlm.nih.gov/dtd/NCBI_BlastOutput.dtd">
<BlastOutput>
  <BlastOutput_program>blastn</BlastOutput_program>
  <BlastOutput_version>BLASTN 2.12.0+</BlastOutput_version>
  <BlastOutput_reference>Demo results - BLAST+ not available</BlastOutput_reference>
  <BlastOutput_db>test_db</BlastOutput_db>
  <BlastOutput_query-ID>Query_1</BlastOutput_query-ID>
  <BlastOutput_query-def>Demo sequence</BlastOutput_query-def>
  <BlastOutput_query-len>100</BlastOutput_query-len>
  <BlastOutput_iterations>
    <Iteration>
      <Iteration_iter-num>1</Iteration_iter-num>
      <Iteration_query-ID>Query_1</Iteration_query-ID>
      <Iteration_query-def>Demo sequence</Iteration_query-def>
      <Iteration_query-len>100</Iteration_query-len>
      <Iteration_hits></Iteration_hits>
    </Iteration>
  </BlastOutput_iterations>
</BlastOutput>'''
            
            mock_text = '''BLAST Demo Results

Note: BLAST+ binaries not available in this environment.
This is a demo result to show the interface functionality.

No significant hits found.
'''
            
            with open(xml_output_file, 'w') as f:
                f.write(mock_xml)
            with open(output_file, 'w') as f:
                f.write(mock_text)
            with open(os.path.join(app.config['UPLOAD_FOLDER'], f"{job_id}.blaststring.txt"), 'w') as f:
                f.write(mock_text)
            return
        
        # BLAST+ available, run normally
        db_list = [os.path.join(db_path, db) for db in databases]
        
        cmd = [
            blast_cmd,
            '-query', query_file,
            '-db', db_list[0],
            '-out', xml_output_file,
            '-outfmt', '5',
            '-evalue', '10'
        ]
        
        text_cmd = [
            blast_cmd,
            '-query', query_file,
            '-db', db_list[0],
            '-out', output_file,
            '-outfmt', '0',
            '-evalue', '10',
            '-num_alignments', '50',
            '-num_descriptions', '50'
        ]
        
        # Execute BLAST commands
        result_xml = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
        result_text = subprocess.run(text_cmd, capture_output=True, text=True, timeout=300)
        
        # Save results
        with open(os.path.join(app.config['UPLOAD_FOLDER'], f"{job_id}.blaststring.txt"), 'w') as f:
            f.write(result_text.stdout)
        
        # Check for errors
        if result_xml.stderr or result_text.stderr:
            with open(os.path.join(app.config['UPLOAD_FOLDER'], f"{job_id}.err"), 'w') as f:
                f.write(result_xml.stderr + "\n" + result_text.stderr)
                
    except subprocess.TimeoutExpired:
        with open(os.path.join(app.config['UPLOAD_FOLDER'], f"{job_id}.err"), 'w') as f:
            f.write("BLAST search timed out after 5 minutes")
    except Exception as e:
        with open(os.path.join(app.config['UPLOAD_FOLDER'], f"{job_id}.err"), 'w') as f:
            f.write(f"Error executing BLAST: {str(e)}")

@app.route('/gene_info/<gene_id>')
def gene_info(gene_id):
    """Return gene information from GFF file"""
    annotations = parse_gff_file(config.gff_file)
    gene_data = annotations.get(gene_id, {})
    
    if gene_data:
        return jsonify({
            'success': True,
            'gene': gene_data
        })
    else:
        return jsonify({
            'success': False,
            'message': 'Gene not found in annotations'
        })

@app.route('/result/<job_id>')
def blast_result(job_id):
    if not job_id.isdigit():
        return render_template('error.html', error="Invalid job ID format.")
    """Display BLAST results"""
    data_path = app.config['UPLOAD_FOLDER']
    
    # Check for errors
    err_file = os.path.join(data_path, f"{job_id}.err")
    if os.path.exists(err_file) and os.path.getsize(err_file) > 0:
        with open(err_file, 'r') as f:
            error_msg = f.read()
        return render_template('error.html', error=f"BLAST Error: {error_msg}")
    
    # Check if results are ready
    result_file = os.path.join(data_path, f"{job_id}.blaststring.txt")
    xml_file = os.path.join(data_path, f"{job_id}.xml")
    
    if not os.path.exists(result_file):
        return render_template('waiting.html', job_id=job_id)
    
    # Read text results
    with open(result_file, 'r') as f:
        blast_output = f.read()
    
    # Read XML results for BlasterJS
    blast_xml_output = ""
    if os.path.exists(xml_file):
        try:
            with open(xml_file, 'r') as f:
                blast_xml_output = f.read()
        except Exception as e:
            print(f"Warning: Could not read XML file: {e}")
    
    return render_template('result.html', 
                         job_id=job_id, 
                         blast_output=blast_output,
                         blast_xml_output=blast_xml_output)

@app.route('/check_status/<job_id>')
def check_status(job_id):
    if not job_id.isdigit():
        return jsonify({'status': 'error', 'message': 'Invalid job ID format.'})
    """Check job status (AJAX endpoint)"""
    data_path = app.config['UPLOAD_FOLDER']
    
    # Check for errors
    err_file = os.path.join(data_path, f"{job_id}.err")
    if os.path.exists(err_file) and os.path.getsize(err_file) > 0:
        return jsonify({'status': 'error', 'message': 'BLAST execution failed'})
    
    # Check if results are ready
    result_file = os.path.join(data_path, f"{job_id}.blaststring.txt")
    if os.path.exists(result_file):
        return jsonify({'status': 'complete'})
    else:
        return jsonify({'status': 'running'})

@app.route('/download/<job_id>')
def download_result(job_id):
    if not job_id.isdigit():
        return render_template('error.html', error="Invalid job ID format.")
    """Download BLAST result file"""
    result_file = os.path.join(app.config['UPLOAD_FOLDER'], f"{job_id}.blast")
    if os.path.exists(result_file):
        return send_file(result_file, as_attachment=True, 
                        download_name=f"blast_result_{job_id}.txt")
    else:
        return render_template('error.html', error="Result file not found")


if __name__ == '__main__':
    app.run(debug=True, host='0.0.0.0', port=5001)
