# Cloud editorial recovery

The sealed editorial overlay is stored in the technical branch, not in Pages:

- `editorial/batch-46336687878/editorial-packets.cms`
- `editorial/batch-46336687878/manifest.json`

It contains the Russian replacement strings for three exact cleaned captures from source run 46336687878. The manifest contains only metadata. Retrieve the matching encrypted source archive and overlay, verify ciphertext SHA-256 against their manifests, and decrypt both with the authorized recipient key in the private cloud environment. Do not upload the recipient private key or decrypted artifacts to the public repository.

Apply the decrypted ZIPs with:

```sh
python scripts/restore_editorial.py source.zip overlay.zip manifest.json private-review
```

The recovery verifies raw and cleaned hashes, capture/run identity, node count, all original DOM replacement checks, and final rendered hashes before writing to a new directory. It does not publish the restored HTML. Missing images remain missing; the monthly developer-blog pages contain only the text actually present in their archival listings. Public release requires separate editorial and publication eligibility checks.
