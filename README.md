# Lecture 06 – Quorum-Based Key-Value Store (Voting Rules)

## Thông tin chung

| Mục | Thông tin |
| :--- | :--- |
| **Trường / Khoa** | Khoa Công nghệ Thông tin 2, Học viện Công nghệ Bưu chính Viễn thông – Phân viện Thành phố Hồ Chí Minh (PTITHCM) |
| **Môn học phần** | `INT1405` – Hệ thống Phân tán (Distributed Systems) |
| **Sinh viên thực hiện** | Võ Nguyễn Bảo Hưng |
| **Mã sinh viên (MSSV)** | `N23DCCN092` |
| **Email sinh viên** | `n23dccn092@student.ptithcm.edu.vn` |

---

## Mô tả bài tập

- **Chương / Bài giảng:** Chương 6 (Lecture 06 – Consistency and Replication)
- **Nhóm bài tập:** Group 1 – Attendance Labs
- **Tên bài tập:** Quorum-Based Key-Value Store (Voting Rules)
- **Ngôn ngữ / Stack:** Python 3 (thư viện chuẩn)
- **Yêu cầu kỹ thuật cốt lõi:** Implement and validate Gifford's quorum inequalities (`NR + NW > N` and `NW > N/2`) across simulated read/write configs.
- **Sản phẩm bàn giao (Deliverables):** Quorum validator script, read-heavy vs. balanced test cases, console trace.
- **Tiêu chí đánh giá (Rubric – 10 điểm):**
  - **Gifford Quorum Inequality Validation (45%):** Correct enforcement of `NR + NW > N` and `NW > N/2` overlap rules.
  - **Read/Write Configuration Tests (35%):** Demonstrates read-heavy, write-heavy, and crash-tolerance scenarios.
  - **Documentation & Trace Output (20%):** Clear console output and concise explanation of quorum trade-offs.

---

## Hướng dẫn cài đặt và thực thi

1. **Cài đặt:** Yêu cầu **Python 3.10+** (không cần thư viện ngoài).
2. **Kiểm tra bất đẳng thức Gifford cho một cấu hình `(N, NR, NW)` bất kỳ:**
   ```bash
   python lect6/quorum_kv.py --check 5 3 3
   python lect6/quorum_kv.py --check 5 1 5
   python lect6/quorum_kv.py --check 5 2 2
   ```
3. **Chạy mô phỏng kho Key-Value tương tác (`quorum>`):**
   ```bash
   python lect6/quorum_kv.py --n 5 --nr 3 --nw 3
   ```
   Trong dấu nhắc `quorum>`, dùng các lệnh: `put KEY VALUE`, `get KEY`, `order R5 R4 R3 R2 R1`, `crash R5`, `recover R5`, `config NR NW`, `check N NR NW`, `status`, `quit`. (Thêm cờ `--unsafe` nếu muốn thử cấu hình vi phạm quy tắc để quan sát hiện tượng stale read.)

---

## Ảnh chụp màn hình kết quả chạy chương trình

![Kết quả chạy chương trình Lecture 06](screenshots/demo.png)

---

## Báo cáo kỹ thuật & Kết quả thực nghiệm chi tiết

**Môn học:** Các Hệ Thống Phân Tán (Distributed Systems — INT1405)  
**Bài giảng:** Lecture 06 – Consistency and Replication (Slides 37–38, Gifford 1979)  
**Mã nguồn:** [quorum_kv.py](quorum_kv.py)  
**Log thực nghiệm:** [quorum_trace.log](quorum_trace.log)

---

## 1. Mục tiêu

Cài đặt bộ kiểm chứng quy tắc bỏ phiếu **Gifford's Quorum Voting** và kho lưu trữ Key-Value mô phỏng gồm $N$ bản sao (replicas) nhằm chứng minh bằng thực nghiệm hai bất đẳng thức giao nhau bắt buộc:

- **Quy tắc 1 (Read–Write Overlap):** $N_R + N_W > N$ — đảm bảo tập đọc và tập ghi luôn giao nhau ít nhất 1 bản sao chứa phiên bản mới nhất.
- **Quy tắc 2 (Write–Write Overlap):** $N_W > N/2$ (tương đương $2 N_W > N$) — đảm bảo hai tập ghi đồng thời luôn giao nhau ít nhất 1 bản sao để ngăn xung đột ghi (*split-brain writes*).

---

## 2. Kiến trúc & Cơ chế cài đặt

```text
                       Client / Test Driver
                                |
                   validate_quorum(N, NR, NW)
                   - Rule 1: NR + NW > N
                   - Rule 2: 2 * NW > N
                                |
                                v
                   +-------------------------+
                   |     QuorumKVStore       |
                   |  - select NR / NW alive |
                   |  - read: max(version)   |
                   |  - write: max(ver) + 1  |
                   +------------+------------+
                                |
         +----------+-----------+-----------+----------+
         |          |           |           |          |
         v          v           v           v          v
       [ R1 ]     [ R2 ]      [ R3 ]      [ R4 ]     [ R5 ]
      (ver,val)  (ver,val)   (ver,val)   (ver,val)  (ver,val)
```

| Thành phần | Vai trò |
| :--- | :--- |
| `validate_quorum(n, nr, nw)` | Kiểm tra biên $1 \le N_R, N_W \le N$, kiểm chứng Quy tắc 1 & Quy tắc 2, tính độ giao tối thiểu và ngưỡng chịu lỗi đọc/ghi ($N - N_R$, $N - N_W$). |
| `Replica` | Lưu trữ cặp `(value, version)` độc lập và trạng thái `alive` phục vụ mô phỏng sập nút (`crash` / `recover`). |
| `QuorumKVStore` | Thực thi `read()` (thu thập $N_R$ phiếu, chọn bản ghi có `version` cao nhất) và `write()` (đọc `max_ver` trên $N_W$ nút, ghi `max_ver + 1` xuống $N_W$ nút). |
| `run_scenarios()` | Chạy ma trận kiểm chứng 7 cấu hình và 4 kịch bản thực nghiệm (Read-Heavy, Balanced Majority, Asymmetric Trade-off, Invalid Stale-Read Proof). |

---

## 3. Ma trận kiểm chứng bất đẳng thức Gifford ($N = 5$)

| Cấu hình | Quy tắc 1 ($N_R + N_W > 5$) | Quy tắc 2 ($N_W > 2.5$) | Hợp lệ | Chịu lỗi Đọc ($N - N_R$) | Chịu lỗi Ghi ($N - N_W$) | Đặc trưng |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| `N=5, NR=1, NW=5` | PASS (6 > 5) | PASS (5 > 2.5) | **YES** | 4 | 0 | **Read-Heavy (ROWA)** — đọc cực nhanh, ghi phải đủ 5 nút |
| `N=5, NR=2, NW=4` | PASS (6 > 5) | PASS (4 > 2.5) | **YES** | 3 | 1 | **Read-Optimized** — ưu tiên đọc, chịu 1 nút sập khi ghi |
| `N=5, NR=3, NW=3` | PASS (6 > 5) | PASS (3 > 2.5) | **YES** | 2 | 2 | **Balanced Majority** — $N_W$ nhỏ nhất hợp lệ cho $N=5$, chịu 2 nút sập cả đọc lẫn ghi |
| `N=5, NR=4, NW=3` | PASS (7 > 5) | PASS (3 > 2.5) | **YES** | 1 | 2 | **Write-Optimized (Min $N_W$)** — ưu tiên chịu lỗi ghi (2 nút) hơn đọc (1 nút) |
| `N=5, NR=2, NW=2` | **FAIL** (4 ≤ 5) | **FAIL** (2 ≤ 2.5) | **NO** | — | — | Vi phạm cả 2 quy tắc → đọc dữ liệu cũ & split-brain |
| `N=5, NR=4, NW=2` | PASS (6 > 5) | **FAIL** (2 ≤ 2.5) | **NO** | — | — | Vi phạm Quy tắc 2 → 2 lệnh ghi đồng thời có thể không giao nhau |
| `N=5, NR=1, NW=3` | **FAIL** (4 ≤ 5) | PASS (3 > 2.5) | **NO** | — | — | Vi phạm Quy tắc 1 → lệnh đọc có thể chọn nút chưa được ghi |

> **Lưu ý về cấu hình Write-Heavy:** Vì Quy tắc 2 bắt buộc $N_W \ge \lfloor N/2 \rfloor + 1$, với $N = 5$ giá trị $N_W$ nhỏ nhất hợp lệ là `3`. Do đó cấu hình tối ưu cho ghi có khả năng chịu lỗi ghi cao nhất là `NW = 3` (ví dụ `NR = 3, NW = 3` hoặc `NR = 4, NW = 3`), chịu được tối đa `2` nút sập khi ghi.

---

## 4. Kết quả thực nghiệm (Console Trace)

Chạy lệnh `python lect6/quorum_kv.py` (lưu nguyên văn tại [quorum_trace.log](quorum_trace.log)):

```text
==============================================================================
2. SCENARIO A: READ-HEAVY / ROWA (N=5, NR=1, NW=5)
==============================================================================
[WRITE] key='config' val='v1_prod' v=1 -> quorum=['R1', 'R2', 'R3', 'R4', 'R5'] (NW=5)
[READ ] key='config' -> 'v1_prod' (v=1) | quorum=[R5:v1] (NR=1)
[CLUSTER] R5 CRASHED (alive=4/5)
[EXPECTED WRITE FAIL] QUORUM_FAILED: only 4 alive replicas available, need 5
[CLUSTER] R4 CRASHED (alive=3/5)
[CLUSTER] R3 CRASHED (alive=2/5)
[CLUSTER] R2 CRASHED (alive=1/5)
[READ ] key='config' -> 'v1_prod' (v=1) | quorum=[R1:v1] (NR=1)
[PASS] Read-Heavy tolerates 4 crashes for reads, 0 crashes for writes.

==============================================================================
3. SCENARIO B: BALANCED MAJORITY / MIN WRITE QUORUM (N=5, NR=3, NW=3)
==============================================================================
[WRITE] key='balance' val='100' v=1 -> quorum=['R1', 'R2', 'R3'] (NW=3)
[READ ] key='balance' -> '100' (v=1) | quorum=[R5:v0, R4:v0, R3:v1] (NR=3)
[CLUSTER] R4 CRASHED (alive=4/5)
[CLUSTER] R5 CRASHED (alive=3/5)
[WRITE] key='balance' val='250' v=2 -> quorum=['R1', 'R2', 'R3'] (NW=3)
[READ ] key='balance' -> '250' (v=2) | quorum=[R1:v2, R2:v2, R3:v2] (NR=3)
[CLUSTER] R3 CRASHED (alive=2/5)
[EXPECTED WRITE FAIL] QUORUM_FAILED: only 2 alive replicas available, need 3
[EXPECTED READ FAIL] QUORUM_FAILED: only 2 alive replicas available, need 3
[PASS] Balanced Majority tolerates up to 2 crashes for both reads and writes.

==============================================================================
4. SCENARIO C: WRITE-OPTIMIZED (NR=4, NW=3) VS READ-OPTIMIZED (NR=2, NW=4)
==============================================================================
[WRITE] key='order' val='paid' v=1 -> quorum=['R1', 'R2', 'R3'] (NW=3)
[CLUSTER] R4 CRASHED (alive=4/5)
[CLUSTER] R5 CRASHED (alive=3/5)
[WRITE] key='order' val='shipped' v=2 -> quorum=['R1', 'R2', 'R3'] (NW=3)
[EXPECTED READ FAIL (NR=4, alive=3)] QUORUM_FAILED: only 3 alive replicas available, need 4
[WRITE] key='item' val='laptop' v=1 -> quorum=['R1', 'R2', 'R3', 'R4'] (NW=4)
[CLUSTER] R4 CRASHED (alive=4/5)
[CLUSTER] R5 CRASHED (alive=3/5)
[READ ] key='item' -> 'laptop' (v=1) | quorum=[R3:v1, R2:v1] (NR=2)
[EXPECTED WRITE FAIL (NW=4, alive=3)] QUORUM_FAILED: only 3 alive replicas available, need 4
[PASS] Asymmetric quorum trade-offs verified.

==============================================================================
5. SCENARIO D: INVALID QUORUM REJECTION & STALE-READ PROOF (N=5, NR=2, NW=2)
==============================================================================
[VALIDATOR REJECTED] Rule 1 failed: NR + NW = 4 <= 5 (reads may miss latest write); Rule 2 failed: NW = 2 <= 2.5 (concurrent writes may split-brain)
[WRITE] key='secret' val='fresh_v1' v=1 -> quorum=['R1', 'R2'] (NW=2)
[READ ] key='secret' -> None (v=0) | quorum=[R4:v0, R5:v0] (NR=2)
[ANOMALY PROVED] Disjoint quorums {R1,R2} and {R4,R5} caused a STALE/MISSING read!

ALL GIFFORD QUORUM TESTS PASSED!
```

---

## 5. Phân tích đánh đổi (Quorum Trade-offs) & Kết luận

- **Read-Heavy (`NR=1, NW=5`):** Chi phí đọc tối thiểu (chỉ hỏi 1 bản sao, chịu tới 4 nút sập khi đọc), nhưng chỉ cần 1 nút sập là toàn bộ thao tác ghi bị chặn. Phù hợp với dữ liệu cấu hình ít thay đổi, đọc rất nhiều.
- **Balanced Majority (`NR=3, NW=3`):** Cân bằng chi phí mạng và độ sẵn sàng — chịu được tối đa 2 nút sập cho cả đọc và ghi, trong khi giao tập đọc `{R5, R4, R3}` và tập ghi `{R1, R2, R3}` luôn chứa ít nhất 1 nút chung (`R3`) mang phiên bản mới nhất.
- **Vi phạm bất đẳng thức (`NR=2, NW=2`):** Bộ kiểm chứng từ chối ngay khi khởi tạo; khi cố tình bỏ qua kiểm tra để kiểm chứng, tập ghi `{R1, R2}` và tập đọc `{R4, R5}` rời nhau hoàn toàn khiến lệnh đọc trả về `None` dù dữ liệu đã được ghi thành công.
