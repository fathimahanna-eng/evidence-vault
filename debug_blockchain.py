from web3 import Web3
from solcx import compile_source, set_solc_version

# Configuration
BLOCKCHAIN_URL = "http://127.0.0.1:7545"
CONTRACT_ADDRESS = "0x7B6d1aCBCcb33ceAcc02669d80556349B8150E74" # From app.py
CONTRACT_FILE = "EvidenceContract.sol"

def debug_blockchain():
    print(f"Connecting to blockchain at {BLOCKCHAIN_URL}...")
    w3 = Web3(Web3.HTTPProvider(BLOCKCHAIN_URL))
    
    if not w3.is_connected():
        print("FAILED: Could not connect to Ganache.")
        return

    print(f"Connected. Block number: {w3.eth.block_number}")
    
    # Check Code at Address
    try:
        code = w3.eth.get_code(CONTRACT_ADDRESS)
        if code == b'' or code == '0x':
            print(f"FAILED: No contract code found at {CONTRACT_ADDRESS}.")
            print("   -> Possible cause: Ganache restarted or contract not deployed.")
            return
        else:
            print(f"Contract code found at {CONTRACT_ADDRESS}.")
    except Exception as e:
        print(f"Error checking contract code: {e}")
        return

    # Compile to get ABI
    print("\nCompiling contract source to get ABI...")
    set_solc_version('0.8.0')
    with open(CONTRACT_FILE, "r") as f:
        source = f.read()
    
    try:
        compiled = compile_source(source)
        contract_id, contract_interface = compiled.popitem()
        abi = contract_interface['abi']
        print("Compilation successful.")
    except Exception as e:
        print(f"Compilation failed: {e}")
        return

    # Instantiate Contract
    contract = w3.eth.contract(address=CONTRACT_ADDRESS, abi=abi)
    w3.eth.default_account = w3.eth.accounts[0]

    # Test Transaction
    print("\nTesting 'storeEvidence'...")
    test_hash = b'\x01' * 32 # Dummy 32-byte hash
    test_timestamp = "2024-01-01T00:00:00"
    test_user = "debug_user"

    try:
        tx_hash = contract.functions.storeEvidence(test_hash, test_timestamp, test_user).transact({'gas': 300000})
        receipt = w3.eth.wait_for_transaction_receipt(tx_hash)
        print(f"Transaction successful. Tx Hash: {receipt.transactionHash.hex()}")
    except Exception as e:
        print(f"Transaction failed: {e}")
        return

    # Test Verification
    print("\nTesting 'verifyEvidence'...")
    try:
        is_valid = contract.functions.verifyEvidence(test_hash).call()
        if is_valid:
             print("Verification successful: Returned True.")
        else:
             print("Verification failed: Returned False (expected True).")
    except Exception as e:
        print(f"Verification call error: {e}")

if __name__ == "__main__":
    debug_blockchain()
