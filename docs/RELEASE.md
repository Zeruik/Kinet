# Kinet 0.12.1 preview · 发布检查表 / Release checklist

0.12.1 prerelease only. Require four native interpreter targets, the full tests, installed history and closed-pipe checks, 0.12.0 cancellation and rollback, x64 UI and Windows native verification. Preserve both published slots. Recheck all nine files, both source archives, signatures and anonymous readback. 仅限预发行，不切换稳定下载。新版本必须独立核验，禁止覆盖旧包。

**Ownership.** Original work belongs to TechABJ, an individual. The only published
contact address is zeruik@qq.com. Preserve upstream copyright, license files and
SBOM entries. An unsigned project commit is not a personal signature. The standalone examples and synthetic demo archive carry the MIT License.
The remainder of the original project retains its own terms.

1. Read the current brief and decisions. Verify the GitHub session's display name
   TechABJ and matching account ID 126167075 before any writes. Its verified login
   at project setup was Zeruik. Stop on a mismatch. Check the exact new repository
   name for collisions and never overwrite, force-push or reuse an unrelated repo.
2. Confirm the same version in code, manuals, UI, launcher, archives, history and
   tag. Match the public identity across vector assets, metadata and documentation.
3. Run the full tests and demo on Windows and independent Linux. Open the packaged
   client, exercise real controls, inspect failure/recovery paths and record the
   method and bounds of measured performance. Keep hardware unverified.
4. Review staged files, history, committer, Git author, public contact allowlist,
   secret patterns, absolute local paths, logs, image pixels and metadata. Check
   the dependency inventory, original attributions and archive contents. Exclude
   private briefs, credentials, personal data and machine-specific output.
5. Build in isolation, verify hashes, install into an empty directory, repeat the
   CLI and desktop checks. Verify the remote HEAD, tag and asset hashes after
   publication. Record issues and the next recovery point without raw logs.

每次发布均需重新核实账号、个人归属、版权来源、版本、可复现证据、安装结果和校验和。
独立样例明确采用 MIT，其他原创内容和第三方许可分别保持原有条款。

### New repository check

The original Kinet working tree started without a remote or any prior commit.
Use the standalone repository name `Kinet` under the verified account. Confirm
the target is vacant at creation. No other project is eligible for a rename
or migration. If resuming after an interruption, verify owner ID, name, remote
URL and matching commit history before continuing an existing publication.

本项目从空的独立工作树开始。先复查同名冲突，再新建 Kinet。禁止改动既有作品。
若发布中断，先核实已到达远端的状态，避免重复创建、推送或上传。

For 0.2.2 match the annotated tag and CI commit, compare every GitHub ZIP and tar.gz member with the tracked tree, scan PNG metadata and nested assets, check notices and CycloneDX, then verify anonymous downloads. Keep 0.2.1 immutable. 禁止将合成格式读回表述为外部客户端验收。

For 0.2.3 preserve 0.2.2, verify both old-reader paths, the receipt trial, interruption, permissions and migration rollback. Keep public downloads unsigned unless separately authorized.

0.3.0 · Preserve the 0.2.3 tag and all eight assets. Check the delivery pipe, queue parity, migration, rollback, public source ZIP and tar.gz, release hashes, notices and anonymous installations.

0.4.0 · Preserve 0.3.0 and its eight assets. Verify the installed reconcile trial, full desktop and CLI suites, fixed archive compatibility, activation and rollback, identical source trees, notices and unsigned asset hashes. Keep the inbox outside the application slots.

0.5.0 · Check the timing digest on all three predictor paths, the independent Node exchange, older reader, version switch and rollback. Preserve the 0.4.0 release. Verify both automatic source archives, all eight unsigned assets, CycloneDX, notices, and anonymous installations.

0.6.0 · Check the four hosted CLI platforms against one revision, the x64 browser runs, clock trial and 0.5.0 rollback. Verify source archives and all eight unsigned assets.

0.7.0 · Require full tests on four hosted targets, installed history CLI, 0.6.0 upgrade and rollback, source archives, SBOM and anonymous verification of eight assets.

0.9.0 · Verify all nine assets including the SDK ZIP and its 17 entries, main and candidate CI, both source archives, and unchanged 0.8.0 assets.

0.10.0 · Verify all nine assets including the SDK ZIP and its 19 entries, main and candidate CI, both source archives, and unchanged 0.9.0 assets.

0.11.0 · Verify six web downloads, all nine release assets, the two GitHub source archives, independently recomputed climate downloads and refusal of an incompatible CSV. Preserve 0.10.0 and its nine digests. Confirm activation, rollback and data retention.

K47 · 0.12.0 candidate · Retain 0.11.0 assets. Require final commit CI, native and portable checks, source archives, public binary readback and signed status disclosure before promoting.
