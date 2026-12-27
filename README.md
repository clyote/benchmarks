# Benchmarks: Clyote, PyAirbyte and Airbyte

One job, three programs: read every row of an API and write it as Parquet files to a Google Cloud Storage bucket. We measured how long it takes, how much processor and memory it uses, and the smallest machine that finishes it.

**Who did this.** The author of [Clyote](https://github.com/clyote/clyote) did, so read it as such. The scripts, the settings and the raw results are here so that you can repeat the test. If a setting is unfair to a program, [open an issue](https://github.com/clyote/benchmarks/issues) and we will run it again.

Measured on 27 December 2026, on Google Cloud virtual machines in `us-central1`, with the bucket in the same region.

## What was compared

| Program | Version | How it ran |
| --- | --- | --- |
| Clyote | 0.1.2 (test API), 0.1.3 (GitHub) | The released Linux x86_64 file, as one process |
| PyAirbyte | 0.71.3 | Python on the machine, with the GCS destination in Docker |
| Airbyte | 2.6.1 | The whole platform, installed with `abctl` on one machine |

[PyAirbyte](https://github.com/airbytehq/PyAirbyte) is Airbyte's own Python library. It runs the same connectors without the platform, so it is the lightest way to use them and the closest to what Clyote is.

They are different kinds of program. Airbyte is a platform: it has a web interface, a scheduler, a history of runs on screen and hundreds of connectors. Clyote is one command-line file and has none of those. Most of the memory that Airbyte uses here is the platform, not the copy of the rows. If you need the platform, this test does not say that you should leave it.

## The GitHub API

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

## A test API

The API is ours ([`api/api.py`](api/api.py)): 1,000 rows a page, 12 fields a row, the same rows for the same address. It takes 50 ms to answer each page, except in the last row of the table, where it answers at once. It runs on Cloud Run in the same region, so this test shows the programs and not the speed of a vendor's API.

Seconds, on a machine with 4 processors and 16 GB (`n2-standard-4`). Median, with the lowest and the highest:

| Rows | Clyote | PyAirbyte | Airbyte, runtime 7.53.0 | Airbyte, runtime 4.3.0 |
| --- | --- | --- | --- | --- |
| 10,000 | 2.8 (2.8 to 2.9) | 16.4 (16.2 to 16.5) | 47.5 (47.3 to 47.7) | 54.9 (54.4 to 55.4) |
| 100,000 | 12.1 (12.0 to 12.5) | 25.4 (25.0 to 25.8) | 60.5 (50.0 to 107.0) | 135.1 (134.6 to 184.7) |
| 1,000,000 | 110.5 (108.0 to 111.8) | 115.8 (113.6 to 116.2) | 150.2 (149.4 to 199.1) | 917.8 (916.9 to 976.5) |
| 1,000,000, no wait | 61.9 (60.2 to 64.4) | 103.6 (103.1 to 106.4) | 128.1 (125.9 to 173.7) | 870.9 (869.9 to 927.3) |

What the job of 1,000,000 rows used:

| | Clyote | PyAirbyte | Airbyte, runtime 7.53.0 | Airbyte, runtime 4.3.0 |
| --- | --- | --- | --- | --- |
| Processor seconds | 32 | 233 | 296 | 1,295 |
| Peak memory | 31 MB | 3.7 GB | 6.5 GB | 4.9 GB |

**Two columns for Airbyte.** A connector made in Airbyte's connector builder ran on runtime 4.3.0 in the version we installed. We put the same connector on the newer runtime by hand, as a Docker image. The newer one is much faster, so compare with that column first.

**At a million rows Clyote and PyAirbyte take almost the same time.** Clyote asks for a page, waits for the answer and only then goes on, so the 50 ms of each page show in full in its time: about 49 of its 110 seconds. PyAirbyte does other work while it waits, and loses only 12 seconds to it. The last row of the table takes the wait away.

### The smallest machine

100,000 rows, on smaller machines. A run counts when every row is in the bucket. The runs here include the first one on each machine.

| Machine | Clyote | PyAirbyte | Airbyte, runtime 4.3.0 |
| --- | --- | --- | --- |
| 1 GB (`e2-micro`) | 35 to 37 s; also with a limit of 32 MB | not tried | not tried |
| 2 GB (`e2-small`) | not needed | failed 3 of 3 | not tried |
| 4 GB (`e2-medium`) | not needed | 70 to 102 s, 3 of 3 | the installation failed, 1 try |
| 8 GB (`e2-standard-2`) | not needed | 54 to 58 s, 3 of 3 | 243 to 418 s, 3 of 3 |

The times of Clyote on 1 GB are the medians of seven memory limits, from 32 MB to 512 MB, three runs each.

### Clyote as a Cloud Run job

One processor and 512 MiB. The time is from the request until the job ends, and most of it for the small jobs is Google starting the container: 10,000 rows took 55 s (25 to 60), 100,000 rows 46 s (44 to 56) and 1,000,000 rows 139 s (136 to 147).

## What this test does not show

- It is one kind of job: a full load, one table at a time, with no transformation.
- It says nothing about how many APIs each program can read. Airbyte has far more connectors.
- Clyote stops at 100 pages and 100,000 rows a run unless the pipeline raises the limits. We raised them. It takes at most 1,000,000 rows of a table in one run.
- Clyote ran with `layout: flat_parts`, which puts the files of the table in a folder of their own at the end of the run. That copy is part of its time.
- The newer Airbyte runtime ran on the 16 GB machine only.
- The programs do not write the same bytes: Airbyte and PyAirbyte add their own columns, and Clyote adds its own.

## How it was measured

- Each program had a new machine to itself, and the runs on it went one after the other. The machines of the GitHub test worked at the same time, with one token.
- With GitHub, each run waited until at least 2,500 requests of the hour's 5,000 were left, so that no run waited for the limit. One round made before that rule was thrown away.
- One of the three Airbyte runs of each GitHub table is from a first machine. Its script stopped when our check read files that Airbyte was just removing, so a second machine did the others.
- With the test API, Clyote and PyAirbyte ran each case five times (PyAirbyte four times for 10,000 rows) and Airbyte three times.
- The first run on a machine brings images and fills caches. Where a warm-up was made, the raw results mark it with `warmup` and the medians leave it out.
- The time is what a person waits: from the command, or from the request to sync, until it ends.
- Memory and processor come from the machine's control groups ([`measure.py`](api/measure.py)), read while the job runs. For Airbyte they add the whole platform. Memory is what the programs hold for themselves (anonymous memory), without the cache of files.
- After every run a script reads the Parquet files back from the bucket and counts the rows and the distinct ids. A run is right only when the two numbers agree and, with the test API, match the rows asked for.

## Repeat it

You need a Google Cloud project with billing. The machines delete themselves at the end, and the bucket stays until you delete it.

- `api/setup.sh` makes the bucket, a service account and the API. `api/vm.sh ROLE MACHINE CASES REPEAT` starts a machine for `clyote`, `pyairbyte` or `airbyte`.
- `github/setup.sh` and `github/vm.sh` do the same for GitHub. Put a token that reads public repositories in `gs://YOUR_BUCKET/private/gh.token`.
- `python3 summary.py` prints the medians of the files in `results/`.

The scripts are the ones we ran, so they expect the kit in the home folder of Cloud Shell: `~/kit` for the test API and `~/kitgh` for GitHub.

## License

[Apache-2.0](LICENSE). Airbyte and PyAirbyte are products of Airbyte, Inc., which had no part in this test.
