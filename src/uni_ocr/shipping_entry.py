from module_launcher import main

if __name__ == '__main__':
    import sys
    if '--proof-ocr-worker' in sys.argv[1:]:
        from proof_worker_entry import main as worker
        raise SystemExit(worker())
    raise SystemExit(main('shipping'))
