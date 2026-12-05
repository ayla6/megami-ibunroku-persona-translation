;; =============================================================
;; Full fusion preview (--mods=full-fusion-preview): ADV.BIN.
;;
;; The fusion result page (FusePersonaDraw, 0x8009F8E8) draws the result's
;; definition: six skills, a rule in the seventh row, the definition's stats
;; and magic. What the fusion adds on top - the pair's bonus and inherited
;; skill (FuseApplyBonus), an offered item's skill, stats and magic - only
;; lands when FuseExecute (0x8009FFCC) builds the record, so the page never
;; showed it.
;;
;; The page now runs the same steps first: a free Persona record is saved,
;; filled (PersonaFill), given the pair's bonus (FuseApplyBonus) and, when
;; the fusion's flag is set, the item's bonus exactly as FuseExecute adds
;; it, then clamped like FuseExecute does. Its stats, magic and seventh
;; skill go into a copy of the definition, the record is restored, and the
;; retail page draws that copy with a seventh skill row (DrawSpellName
;; draws retail's rule in it when it stays empty).
;;
;; A random item's roll is made again when the fusion runs, so its bonus is
;; left out. Accidents are decided when the fusion runs and are not shown.
;; With no free record (FuseExecute would have none either) the page shows
;; the definition with an empty seventh row.
;;
;; Every caller passes built = 0, so the page's built-record half
;; (0x8009FC74..0x8009FF80) is never run: the code takes its start, the
;; data its end. Its middle (0x8009FE38..0x8009FE84) is latin-alphabet's
;; ADV_FUSE_SITE_B and stays untouched.
;; =============================================================

FFP_PERSONAS        equ 0x801F1DAC      ; g_personas, 0x40-byte records
FFP_FUSE            equ 0x801F1B8C      ; g_fuse (FuseCompute's result)
FFP_FIND_FREE       equ 0x800B0F74      ; PersonaFindFree() -> slot or -1
FFP_FILL            equ 0x800B1014      ; PersonaFill(slot, persona)
FFP_APPLY_BONUS     equ 0x800A0C5C      ; FuseApplyBonus(slot, kind, rank)
FFP_PAGE_DEF        equ 0x8009F970      ; the page's definition half (s3 = def)
FFP_BUILT_START     equ 0x8009FC74      ; the built-record half, never run
FFP_BUILT_SITE_B    equ 0x8009FE38      ; latin-alphabet's name write inside it
FFP_BUILT_DATA      equ 0x8009FE84
FFP_BUILT_END       equ 0x8009FF80      ; the shared tail both halves end in
FFP_DEF_SIZE        equ 0x2C

;; g_fuse's fields and the item bonus FuseItemBonus leaves after it
FFP_KIND            equ 0x02            ; FuseApplyBonus's kind
FFP_RANK            equ 0x04            ; FuseApplyBonus's rank
FFP_PERSONA         equ 0x06
FFP_FLAG            equ 0x08            ; the item's bonus applies
FFP_BONUS_MAG       equ 0x20            ; added to magic attack and defence
FFP_BONUS_STAT      equ 0x22            ; five shorts, their low bytes added
FFP_BONUS_RANDOM    equ 0x2E            ; a random item: rolled again on fusing
FFP_BONUS_SKILL     equ 0x30            ; the seventh skill

;; the page goes through the preview for every Persona it shows
.org 0x8009F968
    j       ffp_preview                 ; was: bnez s0 (built), the built half
    nop

;; seven skill rows instead of six
.org 0x8009F9F8
    slti    v0, s1, 7

;; retail's rule under the sixth row: DrawSpellName now draws it in an
;; empty seventh row, and over a filled one it would hide the skill
.org 0x8009FA18
    nop

.org FFP_BUILT_START
.area FFP_BUILT_SITE_B - FFP_BUILT_START

;; s3 = the result's definition. s0..s2 are the page's own saved registers,
;; set again by the definition half before it uses them.
ffp_preview:
    li      s0, ffp_def
    move    t0, s3
    move    t1, s0
    addiu   t2, s3, FFP_DEF_SIZE
@@copy_def:
    lw      v0, 0(t0)
    addiu   t0, t0, 4
    sw      v0, 0(t1)
    bne     t0, t2, @@copy_def
    addiu   t1, t1, 4
    sb      zero, 0x26(s0)              ; the definition's byte after its six skills

    jal     FFP_FIND_FREE
    nop
    sll     s1, v0, 16
    sra     s1, s1, 16
    bltz    s1, @@show
    sll     s2, s1, 6
    li      at, FFP_PERSONAS
    addu    s2, s2, at                  ; the borrowed record

    li      t1, ffp_saved
    move    t0, s2
    addiu   t2, s2, 0x40
@@save:
    lw      v0, 0(t0)
    addiu   t0, t0, 4
    sw      v0, 0(t1)
    bne     t0, t2, @@save
    addiu   t1, t1, 4

    move    a0, s1
    lui     a1, FFP_FUSE >> 16
    jal     FFP_FILL
    lhu     a1, (FFP_FUSE & 0xFFFF) + FFP_PERSONA(a1)
    move    a0, s1
    lui     a1, FFP_FUSE >> 16
    lh      a1, (FFP_FUSE & 0xFFFF) + FFP_KIND(a1)
    lui     a2, FFP_FUSE >> 16
    jal     FFP_APPLY_BONUS
    lh      a2, (FFP_FUSE & 0xFFFF) + FFP_RANK(a2)

    ;; the item's bonus, as FuseExecute adds it
    li      t3, FFP_FUSE
    lhu     v0, FFP_FLAG(t3)
    lhu     v1, FFP_BONUS_RANDOM(t3)
    beqz    v0, @@clamp
    lhu     t4, FFP_BONUS_MAG(t3)       ; (delay)
    bnez    v1, @@clamp
    addiu   t5, t3, FFP_BONUS_STAT      ; (delay)
    addiu   t0, s2, 0x26
    addiu   t2, s2, 0x2B
@@add_stat:
    lbu     v0, 0(t0)
    lbu     v1, 0(t5)
    addiu   t5, t5, 2
    addu    v0, v0, v1
    sb      v0, 0(t0)
    addiu   t0, t0, 1
    bne     t0, t2, @@add_stat
    nop
    lhu     v0, 0x10(s2)
    lhu     v1, 0x12(s2)
    addu    v0, v0, t4
    addu    v1, v1, t4
    sh      v0, 0x10(s2)
    sh      v1, 0x12(s2)
    lhu     v0, FFP_BONUS_SKILL(t3)
    lbu     v1, FFP_BONUS_SKILL(t3)
    beqz    v0, @@clamp
    nop
    sb      v1, 0x3A(s2)

    ;; a stat at 0 or past 0x7F becomes 1
@@clamp:
    addiu   t0, s2, 0x26
    addiu   t2, s2, 0x2B
    ori     t1, zero, 1
@@clamp_stat:
    lbu     v0, 0(t0)
    nop
    beqz    v0, @@one
    sltiu   v0, v0, 0x80
    bnez    v0, @@next
    nop
@@one:
    sb      t1, 0(t0)
@@next:
    addiu   t0, t0, 1
    bne     t0, t2, @@clamp_stat
    nop

    ;; into the definition's copy: stats, magic, the seventh skill
    addiu   t0, s2, 0x26
    addiu   t1, s0, 0x15
@@copy_stat:
    lbu     v0, 0(t0)
    addiu   t0, t0, 1
    sb      v0, 0(t1)
    bne     t0, t2, @@copy_stat
    addiu   t1, t1, 1
    lhu     v0, 0x10(s2)
    lhu     v1, 0x12(s2)
    lbu     t4, 0x3A(s2)
    sh      v0, 4(s0)
    sh      v1, 6(s0)
    sb      t4, 0x26(s0)

    ;; the borrowed record back as it was
    li      t0, ffp_saved
    move    t1, s2
    addiu   t2, t0, 0x40
@@restore:
    lw      v0, 0(t0)
    addiu   t0, t0, 4
    sw      v0, 0(t1)
    bne     t0, t2, @@restore
    addiu   t1, t1, 4

@@show:
    j       FFP_PAGE_DEF
    move    s3, s0                      ; (delay) the page draws the copy

.endarea

.org FFP_BUILT_DATA
.area FFP_BUILT_END - FFP_BUILT_DATA
.align 4
ffp_def:
    .fill FFP_DEF_SIZE, 0
ffp_saved:
    .fill 0x40, 0
.endarea
