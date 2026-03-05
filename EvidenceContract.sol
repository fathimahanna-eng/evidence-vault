// SPDX-License-Identifier: MIT
pragma solidity ^0.8.0;

contract EvidenceStorage {

    struct Evidence {
        bytes32 fileHash;      // SHA-256 hash
        string timestamp;      // ISO timestamp
        string uploadedBy;     // username
    }

    Evidence[] public evidences;

    // Mapping from fileHash to existence for verification
    mapping(bytes32 => bool) private fileExists;

    // Store evidence and mark it as existing
    function storeEvidence(
        bytes32 _fileHash,
        string memory _timestamp,
        string memory _uploadedBy
    ) public {
        evidences.push(Evidence(_fileHash, _timestamp, _uploadedBy));
        fileExists[_fileHash] = true;
    }

    // Verify if a given hash exists
    function verifyEvidence(bytes32 _fileHash) public view returns (bool) {
        return fileExists[_fileHash];
    }

    // Optional: get evidence details by index
    function getEvidence(uint index)
        public
        view
        returns (bytes32, string memory, string memory)
    {
        Evidence memory e = evidences[index];
        return (e.fileHash, e.timestamp, e.uploadedBy);
    }

    // Get total number of evidences
    function getEvidenceCount() public view returns (uint) {
        return evidences.length;
    }
}
