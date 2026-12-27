"""Paper-only API credentials in the user's macOS login Keychain.

Never print credentials, pass a secret as a command argument, or write .env files.
Only the owner runs setup; it uses Apple's native hidden password prompts.
"""
import argparse
import getpass
import os
import subprocess
import sys

SERVICE="Aaran.QuantDesk.Alpaca.Paper.v1"
ACCOUNTS=("paper-key-id","paper-secret")
SECURITY="/usr/bin/security"

def keychain_get(account):
    if sys.platform!="darwin":
        return None
    try:
        result=subprocess.run([SECURITY,"find-generic-password","-s",SERVICE,"-a",account,"-w"],
                           capture_output=True,text=True,timeout=30,check=False)
    except (OSError,subprocess.TimeoutExpired):
        return None
    return result.stdout.rstrip("\r\n") if result.returncode==0 else None

def credentials():
    key=os.environ.get("ALPACA_PAPER_KEY")
    secret=os.environ.get("ALPACA_PAPER_SECRET")
    if key or secret:
        if not key or not secret:
            raise ValueError("Set both paper credential environment variables or neither")
        return key,secret
    pair=tuple(keychain_get(a) for a in ACCOUNTS)
    if all(pair):
        return pair
    if not sys.stdin.isatty():
        raise SystemExit("Paper credentials unavailable. Run python3 paper_credentials.py setup privately.")
    key=getpass.getpass("Paper-only key ID: ")
    secret=getpass.getpass("Paper-only secret: ")
    if not key or not secret:
        raise ValueError("Paper credentials missing")
    return key,secret

def setup(replace=False):
    if sys.platform!="darwin" or not sys.stdin.isatty():
        raise SystemExit("Run setup yourself in an interactive Mac Terminal")
    print("Store PAPER account credentials in macOS Keychain, not GitHub. "
          "Enter the paper key ID at the first hidden Password prompt and the paper secret at the second.")
    for account in ACCOUNTS:
        if not replace:
            # Check existence without reading any password.
            existing=subprocess.run([SECURITY,"find-generic-password","-s",SERVICE,"-a",account],
                                   stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            if existing.returncode==0:
                print(account+": already exists; not replacing.")
                continue
        cmd=[SECURITY,"add-generic-password","-s",SERVICE,"-a",account]
        if replace:
            cmd.append("-U")
        cmd.append("-w") # Apple security prompts if -w is last; no secret in args/environment.
        print("Enter "+account+" when prompted:",flush=True)
        subprocess.run(cmd,check=True)
    pair=tuple(keychain_get(a) for a in ACCOUNTS)
    if not all(pair):
        raise SystemExit("Keychain entries could not be retrieved; check macOS access.")
    # Verify only through read-only paper account endpoint; never print returned record.
    from historical import reader
    try:
        account=reader(*pair)("https://paper-api.alpaca.markets/v2/account",{})
        if not isinstance(account,dict) or "status" not in account:
            raise ValueError("Unexpected response")
    except Exception:
        raise SystemExit("Keychain saved, but paper-only authentication was not verified. Check both paper credentials.")
    print("Paper credentials saved and verified via paper account GET. No account details printed.")

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=("setup","status"))
    parser.add_argument("--replace",action="store_true",help="Explicitly replace these two keychain entries")
    args=parser.parse_args()
    if args.action=="setup":
        setup(args.replace)
    else:
        # Metadata-only check; no secret retrieval/printing.
        states=[]
        for account in ACCOUNTS:
            r=subprocess.run([SECURITY,"find-generic-password","-s",SERVICE,"-a",account],
                             stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            states.append(r.returncode==0)
        print("Paper Keychain entries present:" if all(states) else "Paper Keychain entries incomplete.")

if __name__=="__main__":
    main()
