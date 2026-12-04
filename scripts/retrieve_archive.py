"""Explicit operator-only read from configured private S3; never overwrites files."""
import argparse
from pathlib import Path
from dotenv import load_dotenv
from app.cloud.s3_storage import S3Archive


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('key', help='Exact pdf_key or evidence_key returned by archive endpoint')
    parser.add_argument('output', type=Path, help='New local destination file')
    args = parser.parse_args()
    load_dotenv(Path(__file__).resolve().parents[1] / '.env')
    if args.output.exists():
        parser.error('Output already exists')
    data = S3Archive.from_env().download(args.key)
    with args.output.open('xb') as output:
        output.write(data)
    print('Verified SHA-256 and saved archive artifact.')


if __name__ == '__main__':
    main()
