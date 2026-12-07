# ViroBlast Flask Application

A Python/Flask conversion of the original PHP ViroBlast application for BLAST sequence searching.

## Features

- **Web-based BLAST interface** - Submit nucleotide and protein sequences for BLAST searches
- **Multiple BLAST programs** - Support for blastn, blastp, blastx, tblastn, and tblastx
- **File upload support** - Upload FASTA files or paste sequences directly
- **Real-time progress tracking** - Monitor job status with automatic page updates
- **Configurable databases** - Easy database management through configuration file
- **Modern web interface** - Clean, responsive design with improved UX

## Installation

### Prerequisites

- Python 3.7 or higher
- NCBI BLAST+ tools installed and configured
- BLAST databases (nucleotide and protein)

### Setup Steps

1. **Clone or extract the application:**
   ```bash
   cd /home/ankush/Downloads/BLAST/flask_viroblast
   ```

2. **Create a virtual environment:**
   ```bash
   python3 -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   ```

3. **Install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

4. **Configure BLAST paths:**
   Edit `viroblast.ini` to set the correct paths to your BLAST+ installation and databases:
   ```ini
   blast+: /path/to/your/blast+/bin
   blastn: your_nt_db => Nucleotide Database Name
   blastp: your_aa_db => Protein Database Name
   ```

5. **Create necessary directories:**
   ```bash
   mkdir -p data db/nucleotide db/protein
   ```

6. **Copy BLAST databases:**
   Copy your BLAST databases to the appropriate directories:
   - Nucleotide databases → `db/nucleotide/`
   - Protein databases → `db/protein/`

## Running the Application

### Development Mode
```bash
python app.py
```

The application will be available at `http://localhost:5000`

### Production Mode
For production deployment, use a WSGI server like Gunicorn:

```bash
pip install gunicorn
gunicorn -w 4 -b 0.0.0.0:5000 app:app
```

## Configuration

### Database Configuration

Edit `viroblast.ini` to configure available databases:

```ini
# BLAST+ executable path
blast+: /usr/local/ncbi/blast/bin

# Database configurations
blastn: nt => NCBI Nucleotide Database, refseq_rna => RefSeq RNA
blastp: nr => NCBI Protein Database, swissprot => SwissProt
blastx: nr => NCBI Protein Database
tblastn: nt => NCBI Nucleotide Database
tblastx: nt => NCBI Nucleotide Database
```

### Application Settings

Key settings in `app.py`:

- `UPLOAD_FOLDER`: Directory for temporary files (default: 'data')
- `MAX_CONTENT_LENGTH`: Maximum file upload size (default: 16MB)
- `SECRET_KEY`: Change this for production use

## Usage

1. **Access the web interface** at `http://localhost:5000`

2. **Submit a BLAST search:**
   - Enter FASTA sequences in the text area, OR
   - Upload a FASTA file
   - Select the BLAST program (blastn, blastp, etc.)
   - Choose target database(s)
   - Click "Basic search" or "Advanced search"

3. **Monitor progress:**
   - The system will show a progress page
   - Results appear automatically when complete
   - Download results or start a new search

## File Structure

```
flask_viroblast/
├── app.py                 # Main Flask application
├── requirements.txt       # Python dependencies
├── viroblast.ini         # BLAST configuration
├── README.md             # This file
├── data/                 # Temporary files and results
├── db/                   # BLAST databases
│   ├── nucleotide/       # Nucleotide databases
│   └── protein/          # Protein databases
├── static/               # Static web assets
│   ├── css/
│   │   └── viroblast.css
│   └── js/
│       ├── viroblast.js
│       └── sorttable.js
└── templates/            # HTML templates
    ├── base.html
    ├── index.html
    ├── result.html
    ├── waiting.html
    └── error.html
```

## API Endpoints

- `GET /` - Main search interface
- `POST /submit` - Submit BLAST job
- `GET /result/<job_id>` - View results
- `GET /check_status/<job_id>` - Check job status (AJAX)
- `GET /download/<job_id>` - Download result file

## Troubleshooting

### Common Issues

1. **BLAST not found:**
   - Ensure BLAST+ is installed and path is correct in `viroblast.ini`
   - Test BLAST installation: `blastn -version`

2. **Database errors:**
   - Verify database files exist in specified directories
   - Check database format with `blastdbcmd -info -db <database_name>`

3. **Permission errors:**
   - Ensure write permissions for `data/` directory
   - Check file ownership and permissions

4. **File upload issues:**
   - Verify file is in FASTA format
   - Check file size (max 16MB by default)
   - Ensure proper file extensions (.fasta, .fa, .txt)

### Logs and Debugging

- Enable Flask debug mode: Set `debug=True` in `app.run()`
- Check error files in `data/` directory: `<job_id>.err`
- Monitor system logs for BLAST execution errors

## Migration from PHP Version

This Flask application provides the same functionality as the original PHP ViroBlast with these improvements:

- **Better error handling** and user feedback
- **Improved security** with file validation and sanitization  
- **Modern web standards** with responsive design
- **Enhanced configuration** management
- **Real-time status updates** via AJAX

### Key Differences

- Configuration uses the same `viroblast.ini` format
- Database structure remains compatible
- All BLAST programs and parameters supported
- Enhanced file upload validation
- Improved progress tracking

## License

This application maintains compatibility with the original ViroBlast licensing terms.

## Support

For issues and questions:
1. Check the troubleshooting section above
2. Verify BLAST+ installation and configuration
3. Review application logs and error files
4. Ensure proper file permissions and database setup
