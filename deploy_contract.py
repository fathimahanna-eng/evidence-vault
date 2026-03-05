from solcx import compile_source, set_solc_version
from web3 import Web3

# Set Solidity version
set_solc_version('0.8.0')

# Read contract source code
with open("EvidenceContract.sol", "r") as file:
    contract_source_code = file.read()

# Compile contract
compiled_sol = compile_source(contract_source_code)
contract_id, contract_interface = compiled_sol.popitem()

abi = contract_interface['abi']
bytecode = contract_interface['bin']

# Connect to Ganache
w3 = Web3(Web3.HTTPProvider("http://127.0.0.1:7545"))

# Set first Ganache account as deployer
w3.eth.default_account = w3.eth.accounts[0]

# Create contract object
Evidence = w3.eth.contract(abi=abi, bytecode=bytecode)

# Deploy contract
tx_hash = Evidence.constructor().transact()
tx_receipt = w3.eth.wait_for_transaction_receipt(tx_hash)

print("Contract deployed successfully!")
print("Contract Address:", tx_receipt.contractAddress)
