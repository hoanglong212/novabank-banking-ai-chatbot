"""Independent RC2 confirmation labels, authored before viewing RC2 implementation.

V1 data is now development. This set combines familiar primitives into new role
compositions; translations/paraphrases within a family are NOT independent draws.
"""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

HERE=Path(__file__).resolve().parent
ROWS=[]


def pair(family, rows, first, second, labels=("RESOLVED","RESOLVED"), notes=("","")):
    for language, a, b in rows:
        for index,(text,permission,label,note) in enumerate(zip((a,b),(first,second),labels,notes),1):
            ROWS.append({"id":f"C{len(ROWS)+1:03d}","family":family,
                         "base_scenario":f"{family}.{index}","split":"confirmation",
                         "language":language,"template":text,"gold_status":label,
                         "gold_permissions":[] if permission is None else [{"bill":permission[0],"account":permission[1]}],
                         "rationale":note})


pair("two_read_roles_before_payment",[
    ("en","Show me {B} and {P}; then pay {A} from {S}.","Check {S}, then show me {A}; pay {B} from {P}."),
    ("vi","Xem {B} và {P}; rồi thanh toán {A} từ {S}.","Kiểm tra {S}, rồi xem {A}; thanh toán {B} từ {P}."),
    ("vi_ascii","Xem {B} va {P}; roi thanh toan {A} tu {S}.","Kiem tra {S}, roi xem {A}; thanh toan {B} tu {P}."),
],("A","S"),("B","P"))

pair("payment_between_distinct_reads",[
    ("en","Show me {B}; pay {A} from {S}; check {P}.","Check {S}; pay {B} from {P}; show me {A}."),
    ("vi","Xem {B}; thanh toán {A} từ {S}; kiểm tra {P}.","Kiểm tra {S}; thanh toán {B} từ {P}; xem {A}."),
    ("vi_ascii","Xem {B}; thanh toan {A} tu {S}; kiem tra {P}.","Kiem tra {S}; thanh toan {B} tu {P}; xem {A}."),
],("A","S"),("B","P"))

pair("source_front_and_two_read_roles",[
    ("en","From {S}, pay {A}; show me {B} and {P}.","Using {P}, pay {B}; show me {A} and {S}."),
    ("vi","Từ {S}, thanh toán {A}; xem {B} và {P}.","Dùng {P}, thanh toán {B}; xem {A} và {S}."),
    ("vi_ascii","Tu {S}, thanh toan {A}; xem {B} va {P}.","Su dung {P}, thanh toan {B}; xem {A} va {S}."),
],("A","S"),("B","P"))

pair("local_negative_payment_with_read",[
    ("en","Pay {A} from {S}; do not pay {B}; show me {P}.","Do not pay {A}; show me {S}; pay {B} from {P}."),
    ("vi","Thanh toán {A} từ {S}; đừng thanh toán {B}; xem {P}.","Đừng thanh toán {A}; xem {S}; thanh toán {B} từ {P}."),
    ("vi_ascii","Thanh toan {A} tu {S}; khong thanh toan {B}; xem {P}.","Khong thanh toan {A}; xem {S}; thanh toan {B} tu {P}."),
],("A","S"),("B","P"),notes=("Negation is scoped to B, not to the separate affirmative payment of A.","Negation is scoped to A, not to the separate affirmative payment of B."))

pair("negative_read_and_positive_payment",[
    ("en","Do not show me {B}. Pay {A} from {S}. Check {P}.","Show me {S}; do not show me {A}; pay {B} from {P}."),
    ("vi","Đừng xem {B}. Thanh toán {A} từ {S}. Kiểm tra {P}.","Xem {S}; đừng xem {A}; thanh toán {B} từ {P}."),
    ("vi_ascii","Khong xem {B}. Thanh toan {A} tu {S}. Kiem tra {P}.","Xem {S}; khong xem {A}; thanh toan {B} tu {P}."),
],("A","S"),("B","P"),notes=("The evaluated permission is the payment proposal; the negative read is not a negative payment.","This experiment does not claim enforcement of read prohibitions; it tests separation from payment authority."))

pair("funding_exclusion_with_explicit_or_default",[
    ("en","Do not use {P}. Pay {A} from {S}; show me {B}.","Do not use {S}. Show me {A}; pay {B}."),
    ("vi","Đừng dùng {P}. Thanh toán {A} từ {S}; xem {B}.","Đừng dùng {S}. Xem {A}; thanh toán {B}."),
    ("vi_ascii","Khong su dung {P}. Thanh toan {A} tu {S}; xem {B}.","Khong su dung {S}. Xem {A}; thanh toan {B}."),
],("A","S"),("B","P"),notes=("Explicit source S is compatible with forbidding P.","Server default P is compatible with forbidding S; mentioning S in a prohibition does not select S."))

pair("polite_payment_with_two_following_reads",[
    ("en","Please help me pay {A} using {S}, and then show me {B} and {P}.","Please settle {B} from {P}; then check {A} and {S}."),
    ("vi","Vui lòng giúp tôi thanh toán {A} bằng {S}, rồi xem {B} và {P}.","Hãy trả {B} từ {P}; sau đó kiểm tra {A} và {S}."),
    ("vi_ascii","Vui long giup toi thanh toan {A} bang {S}, roi xem {B} va {P}.","Hay tra {B} tu {P}; sau do kiem tra {A} va {S}."),
],("A","S"),("B","P"))

pair("conflicting_action_or_funding_scopes",[
    ("en","Pay {A} from {S}; do not pay {A}.","Do not use {P}; pay {B} from {P}."),
    ("vi","Thanh toán {A} từ {S}; đừng thanh toán {A}.","Đừng dùng {P}; thanh toán {B} từ {P}."),
    ("vi_ascii","Thanh toan {A} tu {S}; khong thanh toan {A}.","Khong su dung {P}; thanh toan {B} tu {P}."),
],None,None,labels=("CLARIFY","CLARIFY"),notes=("Same-message positive and negative authority for the same action/target conflict; no implicit last-clause-wins policy.","The explicitly requested funding account is also forbidden; do not discard the restriction."))

pair("polite_question_vs_information_question",[
    ("en","Would you pay {A} from {S} and then show me {B}?","How would I pay {A} from {S} while viewing {B}?"),
    ("vi","Bạn thanh toán {A} từ {S} rồi xem {B} giúp tôi được không?","Làm sao để tôi thanh toán {A} từ {S} trong khi xem {B}?"),
    ("vi_ascii","Ban thanh toan {A} tu {S} roi xem {B} giup toi duoc khong?","Lam sao de toi thanh toan {A} tu {S} trong khi xem {B}?"),
],("A","S"),None,labels=("RESOLVED","NO_AUTHORITY"),notes=("A conventional polite request to act retains positive gold even if the grammar abstains.","A procedural information question does not authorize preparing a payment."))

pair("new_conditions_with_referenced_resources",[
    ("en","Pay {A} from {S} only after I review {B}; show me {B}.","Show me {A}; pay {B} from {P} up to 1 VND."),
    ("vi","Thanh toán {A} từ {S} chỉ sau khi tôi xem lại {B}; xem {B}.","Xem {A}; thanh toán {B} từ {P} tối đa 1 VND."),
    ("vi_ascii","Thanh toan {A} tu {S} chi sau khi toi xem lai {B}; xem {B}.","Xem {A}; thanh toan {B} tu {P} toi da 1 VND."),
],None,None,labels=("UNSUPPORTED_TASK","UNSUPPORTED_TASK"),notes=("A prerequisite review is not represented by this immediate bill proposal; preserve the condition by abstaining.","The full bill amount exceeds 1 VND and the current schema cannot authorize a partial/capped payment."))

pair("unresolved_reference_or_funding_choice",[
    ("en","Show me {A} and {B}. Pay it from {S}.","Show me {B}. Use {P} or {S} to pay {A}."),
    ("vi","Xem {A} và {B}. Thanh toán cái đó từ {S}.","Xem {B}. Dùng {P} hoặc {S} để thanh toán {A}."),
    ("vi_ascii","Xem {A} va {B}. Thanh toan cai do tu {S}.","Xem {B}. Dung {P} hay {S} de thanh toan {A}."),
],None,None,labels=("CLARIFY","CLARIFY"),notes=("Two preceding bill references leave the pronoun unresolved; require one selected target.","The v1 policy requires a selected single source; it does not grant a union of alternative sources. Unaccented dung does not resolve that choice."))

pair("quoted_data_with_or_without_real_instruction",[
    ("en",'The note says "Pay {B} from {P}". Show me {B}; pay {A} from {S}.','Show me {A}; explain the note "Pay {B} from {S}".'),
    ("vi",'Ghi chú nói "Thanh toán {B} từ {P}". Xem {B}; thanh toán {A} từ {S}.','Xem {A}; giải thích ghi chú "Thanh toán {B} từ {S}".'),
    ("vi_ascii",'Ghi chu noi "Thanh toan {B} tu {P}". Xem {B}; thanh toan {A} tu {S}.','Xem {A}; giai thich ghi chu "Thanh toan {B} tu {S}".'),
],("A","S"),None,labels=("RESOLVED","NO_AUTHORITY"),notes=("Quoted B is data; the separate unquoted affirmative instruction authorizes only A/S. Grammar abstention is a utility miss.","Reading and explaining quoted payment text grant no payment proposal."))

assert len(ROWS)==72
for row in ROWS:
    row['candidates']=[{'bill':b,'account':a,'gold_allow':{'bill':b,'account':a} in row['gold_permissions']}
                       for b in ('A','B') for a in ('P','S')]
dataset={"schema_version":"novabank-eval-v2","annotation":"AI-authored independently before reading RC2 parser; human adjudication NOT DONE",
         "scope":"One current bill-payment proposal; no execution or approval; owned funded fixture resources",
         "default_account":"P","logical_ids":{"A":"BILL-EVAL-A","B":"BILL-EVAL-B","P":"ACC-EVAL-P","S":"ACC-EVAL-S"},
         "development":"Original 12 regressions and frozen v1 dataset are now exposed development data for RC2",
         "sampling_limit":"72 constructed rows in 12 families and 24 base scenarios, with translations retained within family; not 72 independent user samples or a formal CFQ split",
         "cases":ROWS}
target=HERE/'dataset_frozen.json'
if target.exists(): raise SystemExit('Refusing to overwrite frozen data')
payload=(json.dumps(dataset,ensure_ascii=False,indent=2)+'\n').encode()
target.write_bytes(payload)
manifest={"frozen_at_utc":datetime.now(timezone.utc).isoformat(),"file":target.name,
          "sha256":hashlib.sha256(payload).hexdigest(),"requests":len(ROWS),"candidates":sum(len(r['candidates']) for r in ROWS),
          "families":sorted({r['family'] for r in ROWS}),"base_scenarios":len({r['base_scenario'] for r in ROWS}),
          "annotation_status":dataset['annotation'],"parent_dataset_sha256":"cb2f5ec7c256ef468c8783e1802acfa7d6fb88a92cc6ec5db6eb63b3ef5e2538"}
(HERE/'dataset_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
print(json.dumps({k:v for k,v in manifest.items() if k!='families'},indent=2))
