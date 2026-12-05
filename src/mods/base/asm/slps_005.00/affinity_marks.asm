;; WEAK and RESIST marks (base option affinity-marks).
;;
;; affinity_note stands in for BtlApplyAffinity at the six places a hit's
;; damage goes through the target's affinity (btlp/affinity_marks.asm): each
;; passes the address of the target's resist byte instead of the byte, so the
;; answer can be kept on the target. More than the whole damage landing is
;; weak, part of it is resisted; nulled, absorbed and repelled hits, and a
;; plain hit, leave no mark. The mark waits in the actor's spare byte until
;; the hit's number goes up.
;;
;; affinity_mark finishes BtlSpawnHitNumber. When the fighter the number goes
;; up over holds a mark, the word is put in as the number's fifth cell, where
;; the record's own four-cell list was, and the record is drawn through a
;; five-cell list kept for that fighter. The word then appears, moves and goes
;; away with the number. The mark is taken either way, so a later hit that
;; skips the affinity (a fixed amount) shows none.
;;
;; The words are art on the battle mark page (images.tsv: assets/weak.png and
;; assets/resist.png, 64x8 at u 0x80 and 0xC0 of row 0xF8), drawn with the
;; number's palette.
.if AFF_MARK_RESIST != 2
    .error "affinity_note makes the resist mark as 1 << 1"
.endif
.org BATTLE_AFFINITY_CODE
.area BATTLE_AFFINITY_CODE_END - BATTLE_AFFINITY_CODE
;; a2 = the target's resist byte (actor + BTL_ACTOR_RESIST)
affinity_note:
    addiu   sp, sp, -24
    sw      ra, 16(sp)
    sw      a2, 20(sp)
    jal     BTL_APPLY_AFFINITY
    lbu     a2, 0(a2)
    lui     t0, hi(BTL_AFFINITY_LAST)
    lw      t0, lo(BTL_AFFINITY_LAST)(t0)
    lw      t2, 20(sp)
    bltz    v0, @@put                   ; nulled, absorbed or repelled
    move    t1, zero
    slti    t3, t0, 9
    beqz    t3, @@put                   ; more than whole
    ori     t1, zero, AFF_MARK_WEAK
    addiu   t3, t0, -1                  ; some of it, not all (none at all is a null)
    sltiu   t3, t3, 7
    sll     t1, t3, 1                   ; AFF_MARK_RESIST (2) or nothing
@@put:
    lw      ra, 16(sp)
    sb      t1, BTL_ACTOR_AFFINITY - BTL_ACTOR_RESIST(t2)
    jr      ra
    addiu   sp, sp, 24

;; From BtlSpawnHitNumber's return, its frame still up: a2 = the number,
;; 0x14(sp) = the position it was given (&fighter->x).
affinity_mark:
    lw      t0, 0x14(sp)
    nop
    lbu     t1, 0xD2 - 8(t0)            ; the fighter's actor index (mark_num)
    lw      t2, 0x6C - 8(t0)            ; its actor
    sltiu   t3, t1, BTL_ACTOR_COUNT
    beqz    t3, @@out
    nop
    beqz    t2, @@out
    nop
    lbu     t4, BTL_ACTOR_AFFINITY(t2)
    sll     t1, t1, 3
    beqz    t4, @@out
    sb      zero, BTL_ACTOR_AFFINITY(t2)
    lui     t5, hi(BTLP_AFFINITY_FRAMES)
    addiu   t5, t5, lo(BTLP_AFFINITY_FRAMES)
    addu    t5, t5, t1                  ; this fighter's list
    ori     t6, zero, 5
    sw      t6, 0(t5)                   ; five cells, the record's own page
    addiu   t6, a2, 0x88
    sw      t6, 4(t5)
    sw      t5, 0x68(a2)                ; drawn through it
    sll     t4, t4, 3
    lui     t6, hi(affinity_cells - 8)
    addiu   t6, t6, lo(affinity_cells - 8)
    addu    t6, t6, t4
    lw      t7, 0(t6)
    lw      t8, 4(t6)
    sw      t7, 0xA8(a2)                ; the fifth cell
    sw      t8, 0xAC(a2)
@@out:
    move    v0, a2
    lw      ra, 0x28(sp)
    lw      s1, 0x24(sp)
    lw      s0, 0x20(sp)
    jr      ra
    addiu   sp, sp, 0x30

;; x, y, u, v, w, h: centred over the digits, the same width as its art slot
affinity_cells:
    .halfword -32, AFF_MARK_TOP
    .byte 0x80, 0xF8, 64, 8              ; WEAK
    .halfword -32, AFF_MARK_TOP
    .byte 0xC0, 0xF8, 64, 8              ; RESIST
.endarea
