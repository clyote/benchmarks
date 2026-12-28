# Benchmarks: Clyote, PyAirbyte and Airbyte

One job, three programs: read every row of an API and write it as Parquet files to a Google Cloud Storage bucket. We measured how long it takes, how much memory and processor it uses, and how small the machine can be.

**Who did this.** The author of [Clyote](https://github.com/clyote/clyote) did, so read it as such. The scripts, the settings and the raw results are here so that you can repeat the test. If a setting is unfair to a program, [open an issue](https://github.com/clyote/benchmarks/issues) and we will run it again.

## In short

One million rows, on the same machine with 4 processors and 16 GB. Median of 5 runs, 28 December 2026:

| | Clyote 0.1.4 | PyAirbyte 0.71.3 | Airbyte 2.6.1 |
| --- | --- | --- | --- |
| Total time | 110 s | 113 s | 154 s |
| Memory, mean | 28 MB | 3.1 GB | 5.6 GB |
| Memory, highest | 32 MB | 3.6 GB | 6.3 GB |
| Processors in use, mean | 0.28 | 2.04 | 2.08 |
| Processors in use, highest | 0.49 | 3.88 | 3.97 |

**Clyote and PyAirbyte take the same time here.** Clyote asks for one page at a time and stands idle for almost half of the load, waiting for the API. The difference is what each one needs to get there: about 100 times less memory and 7 times less processor. On a machine with 2 processors and 8 GB that shows in the time too: 120 s for Clyote and 239 s for PyAirbyte.

## What was compared

| Program | Version | How it ran |
| --- | --- | --- |
| Clyote | 0.1.4 (test API), 0.1.3 (GitHub) | The released Linux x86_64 file, as one process |
| PyAirbyte | 0.71.3 | Python on the machine, with the GCS destination in Docker |
| Airbyte | 2.6.1, connector runtime 7.53.0 | The whole platform, installed with `abctl` on one machine |

[PyAirbyte](https://github.com/airbytehq/PyAirbyte) is Airbyte's own Python library. It runs the same connectors without the platform, so it is the lightest way to use them and the closest to what Clyote is.

They are different kinds of program. Airbyte is a platform: it has a web interface, a scheduler, a history of runs on screen and hundreds of connectors. Clyote is one command-line file and has none of those. Most of the memory that Airbyte uses here is the platform, which used 3.3 GB before any job started. If you need the platform, this test does not say that you should leave it.

## A test API

The API is ours ([`api/api.py`](api/api.py)): 1,000 rows a page, 12 fields a row, the same rows for the same address, and 50 ms to answer each page. It runs on Cloud Run in the same region, so this test shows the programs and not the speed of a vendor's API.

**The extraction is the same for the three.** The API counts what it is asked and what it sends. For a million rows each program made 1,001 to 1,003 requests and received 311 to 312 MB from it. The machines, the region, the bucket and the file format are the same too.

### 4 processors and 16 GB (`n2-standard-4`)

Seconds from the command, or from the request to sync, until the load ends. Median of 5 runs, with the lowest and the highest:

| Rows | Clyote | PyAirbyte | Airbyte |
| --- | --- | --- | --- |
| 10,000 | 3.6 (3.5 to 3.6) | 16.3 (16.1 to 16.4) | 50.0 (48.8 to 50.4) |
| 100,000 | 12.9 (12.6 to 13.1) | 25.2 (24.9 to 26.1) | 62.8 (61.4 to 64.0) |
| 1,000,000 | 109.9 (106.7 to 112.2) | 112.5 (111.6 to 115.6) | 154.3 (153.6 to 155.8) |

What each one used while it loaded a million rows, medians of the same runs:

| | Clyote | PyAirbyte | Airbyte |
| --- | --- | --- | --- |
| First request to the API | 1.1 s | 5.3 s | 19.0 s |
| Last page received | 103.4 s | 108.2 s | 129.2 s |
| End of the load | 109.9 s | 112.5 s | 154.3 s |
| Memory, lowest | 10 MB | 38 MB | 3.7 GB |
| Memory, mean | 28 MB | 3.1 GB | 5.6 GB |
| Memory, highest | 32 MB | 3.6 GB | 6.3 GB |
| Processors in use, mean | 0.28 | 2.04 | 2.08 |
| Processors in use, highest | 0.49 | 3.88 | 3.97 |
| Processor seconds | 31 | 230 | 320 |
| Requests to the API | 1,003 | 1,001 | 1,001 |
| Received from the API | 312 MB | 311 MB | 311 MB |

"Processors in use" is 1.0 when one processor works the whole time. The machine has 4, so 4.0 is all of it.

### 2 processors and 8 GB (`e2-standard-2`)

Five runs of each again. Airbyte is in the low-resource mode that its own installer offers for a machine of this size.

| Rows | Clyote | PyAirbyte | Airbyte |
| --- | --- | --- | --- |
| 10,000 | 3.8 (3.7 to 4.0) | 26.6 (25.8 to 27.2) | 86.8 (82.6 to 93.2) |
| 100,000 | 14.2 (14.1 to 14.5) | 54.4 (53.3 to 56.3) | 126.0 (118.8 to 131.3) |
| 1,000,000 | 120.0 (116.1 to 122.6) | 239.0 (236.3 to 245.5) | did not finish, 1 try |

**Airbyte and a million rows.** Its one try did not finish. After 44 minutes the job was still running, with almost no memory left on the machine, and its interface stopped accepting our script. We did not try again.

A million rows on this machine:

| | Clyote | PyAirbyte | Airbyte |
| --- | --- | --- | --- |
| First request to the API | 1.3 s | 7.2 s |  |
| Last page received | 113.3 s | 230.9 s |  |
| End of the load | 120.0 s | 239.0 s |  |
| Memory, lowest | 10 MB | 38 MB |  |
| Memory, mean | 28 MB | 4.5 GB |  |
| Memory, highest | 32 MB | 6.2 GB |  |
| Processors in use, mean | 0.35 | 1.82 |  |
| Processors in use, highest | 0.65 | 1.99 |  |
| Processor seconds | 42 | 437 |  |
| Requests to the API | 1,003 | 1,001 |  |
| Received from the API | 312 MB | 311 MB |  |

### Clyote on less

On a machine with 1 GB of memory (`e2-micro`, a shared processor), Clyote loaded the 10,000 rows in 5.3 s, the 100,000 in 38.5 s and the million in 371.7 s, medians of 3 runs, all right. Its highest memory was the same 32 MB. With a memory limit of 64 MB for the program, the times were the same: 5 runs, one of them with a million rows, all right.

As a Cloud Run job with 1 processor and 512 MiB, five runs of each. The time is from the start of the execution until it ends, and most of it for the small jobs is Google starting the container:

| Rows | Seconds |
| --- | --- |
| 10,000 | 57 (51 to 87) |
| 100,000 | 56 (53 to 65) |
| 1,000,000 | 135 (130 to 148) |

### What a load costs

Google's list price for the machine time of 1,000 loads of a million rows in `us-central1`, on 28 December 2026. Storage, network and the time a machine stays on without work are not in it, and Airbyte's platform is made to stay on:

| Where | Price | Clyote | PyAirbyte | Airbyte |
| --- | --- | --- | --- | --- |
| 4 processors, 16 GB (`n2-standard-4`) | $0.1942 an hour | $5.93 | $6.07 | $8.32 |
| 2 processors, 8 GB (`e2-standard-2`) | $0.0670 an hour | $2.23 | $4.45 | not finished |
| 1 GB, a shared processor (`e2-micro`) | $0.0084 an hour | $0.86 |  |  |
| Cloud Run job, 1 processor, 512 MiB | $0.000018 a processor second, $0.000002 a GiB second | $2.56 | | |

## The GitHub API (first round, 27 December 2026)

Two tables of public repositories, read whole with one token. Clyote used its ready-made source for GitHub, and the others used Airbyte's own GitHub connector (`source-github` 2.9.0 on the platform).

Seconds on a machine with 4 processors and 16 GB (`n2-standard-4`). Median of 3 runs, with the lowest and the highest:

| Table | Rows | Clyote | PyAirbyte | Airbyte |
| --- | --- | --- | --- | --- |
| Commits of `rust-lang/cargo` | 24,291 | 105.5 (103.1 to 111.6) | 110.9 (103.2 to 114.1) | 145.7 (141.2 to 151.6) |
| Issues of `tokio-rs/tokio` | 8,086 | 73.8 (68.1 to 74.0) | 393.5 (389.2 to 394.3) | 424.9 (422.3 to 425.6) |

What each one used, medians of the same runs:

| | Clyote | PyAirbyte | Airbyte |
| --- | --- | --- | --- |
| Commits: peak memory | 32 MB | 912 MB | 4.9 GB |
| Commits: processor seconds | 10 | 78 | 170 |
| Issues: peak memory | 33 MB | 806 MB | 4.7 GB |
| Issues: processor seconds | 4 | 73 | 237 |

**Compare the commits first.** All three ask for 100 commits a page, so GitHub's own speed decides most of the time, and Clyote and PyAirbyte take the same.

**The issues are not a fair race of speed.** Airbyte's connector asks for 10 issues a page and offers no setting for it, so it makes about ten times as many requests as Clyote, which asks for 100. That is most of the difference. It is what a person gets from each program today, and it also uses ten times as much of the 5,000 requests that GitHub allows in an hour.

A few issues were opened during the test, so some runs have 8,087 or 8,088 rows.

### Smaller machines, commits

| Machine | Clyote | PyAirbyte | Airbyte |
| --- | --- | --- | --- |
| 1 GB (`e2-micro`) | 104.3 s, 3 of 3 | not tried | not tried |
| 1 GB with a limit of 64 MB | 102.7 s, 3 of 3 | | |
| 1 GB with a limit of 32 MB | failed 3 of 3, out of memory | | |
| 2 GB (`e2-small`) | not needed | out of memory, 1 try | not tried |
| 4 GB (`e2-medium`) | not needed | 109.5 s, 2 of 2 | not tried |
| 8 GB (`e2-standard-2`) | not needed | not needed | 176.4 s, 2 of 2 |

## From the first round

The first round (27 December, Clyote 0.1.2) also tried these, and the second did not:

- **An API that answers at once**, a million rows on the 16 GB machine: 61.9 s for Clyote, 103.6 s for PyAirbyte and 128.1 s for Airbyte.
- **The connector runtime that Airbyte's connector builder used**, 4.3.0, in place of 7.53.0: 917.8 s for a million rows. We put the newer one in by hand, as a Docker image, and every other number here is with it.
- **Less memory for PyAirbyte**, 100,000 rows: on 2 GB (`e2-small`) it failed 3 of 3, on 4 GB (`e2-medium`) it took 70 to 102 s. Airbyte's installation on 4 GB failed, 1 try.

## What this test does not show

- It is one kind of job: a full load, one table at a time, with no transformation.
- It says nothing about how many APIs each program can read. Airbyte has far more connectors.
- Clyote asks for a page, waits for the answer and only then goes on, so the 50 ms of each page show in full in its time. PyAirbyte does other work while it waits.
- Clyote stops at 100 pages and 100,000 rows a run unless the pipeline raises the limits. We raised them. It takes at most 1,000,000 rows of a table in one run.
- Clyote writes the rows twice, once to stage them and once as the files of the table, and reads the staged ones back. That is part of its time, and why it receives more from the network than the API sent.
- The programs do not write the same bytes: each adds its own columns.

## How it was measured

- Each program had a new machine to itself, and an API of its own, always on. The runs on a machine went one after the other.
- The first run of each case on a machine brings images and fills caches. The raw results mark it with `warmup`, and the medians leave it out.
- Memory and processor come from the machine's control groups ([`measure.py`](api/measure.py)): memory every quarter of a second, processor over each second. For Airbyte they add the whole platform. Memory is what the programs hold for themselves (anonymous memory), without the cache of files, and leaves out the first second. The whole curve of each run is in `results/2026-12-28/*/series`.
- After every run a script reads the Parquet files back from the bucket and counts the rows and the distinct ids. A run is right only when both match the rows asked for. Every run of the second round was right. For one of them, Airbyte with 100,000 rows, the script could not list the files at first, so we counted them again by hand; its line in the results says `checked_again`.
- With GitHub (first round), the machines worked at the same time with one token, and each run waited until at least 2,500 requests of the hour's 5,000 were left. One round made before that rule was thrown away. One of the three Airbyte runs of each table is from a first machine: its script stopped when our check read files that Airbyte was just removing, so a second machine did the others.

## Repeat it

You need a Google Cloud project with billing. The machines delete themselves at the end, and the bucket stays until you delete it.

- `api/setup.sh` makes the bucket, a service account and the API. `api/vm.sh ROLE MACHINE CASES REPEAT` starts a machine for `clyote`, `pyairbyte` or `airbyte`.
- `github/setup.sh` and `github/vm.sh` do the same for GitHub. Put a token that reads public repositories in `gs://YOUR_BUCKET/private/gh.token`.
- `python3 summary.py` prints the medians of the files in `results/`.

The scripts are the ones we ran, so they expect the kit in the home folder of Cloud Shell: `~/kit` for the test API and `~/kitgh` for GitHub.

## License

[Apache-2.0](LICENSE). Airbyte and PyAirbyte are products of Airbyte, Inc., which had no part in this test.
