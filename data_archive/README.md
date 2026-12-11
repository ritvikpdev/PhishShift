# PhishShift data archive

The project's full `data/` folder (raw sources, campaigns, benign pages, warehouse, streams and
results), as of the final run on 2026-12-10. It is a 575 MB `tar.xz` archive, split into parts under
GitHub's 100 MB file limit.

It contains real phishing URLs from the OpenPhish feed history and Phishing.Database. They are
**live, not defanged**: do not open them in a browser or send any request to them.

## Restore

From the project root:

```bash
cat data_archive/phishshift-data.tar.xz.part-* > phishshift-data.tar.xz
sha256sum -c data_archive/SHA256SUMS --ignore-missing   # optional integrity check
tar -xJf phishshift-data.tar.xz                          # creates data/
rm phishshift-data.tar.xz
```

On Windows, run these in Git Bash. Afterwards `make demo` works at once, and `make freeze` finds
everything up to date.
