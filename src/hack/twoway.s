; twoway.s - two-way scrolling for Super Mario Bros. (JU) (PRG0)
;
; This is the new 8 KB code bank (MMC3 bank 2). The game itself stays in
; banks 0, 1, 6 and 7, at the addresses it always had; tools/build.py puts
; the small hooks into it that call the code here. Only bank 2 is ever
; switched: it replaces the game's $A000-$BFFF while this code runs, so
; nothing here may call game code in $A000-$BFFF directly (FarCall does that,
; with the game's own bank put back first).
;
; How it works
; - The cartridge's 8 KB of work RAM ($6000-$7FFF) keeps a copy of every
;   column of the area as the game first draws it (the metatile numbers, 13
;   rows, laid out like the game's own block buffer: one 208-byte block per
;   page).
; - The game keeps 32 columns (two screens) in its block buffer and name
;   tables. Before a column there is drawn over, the copy is brought up to
;   date from the block buffer, so used blocks, broken bricks and taken coins
;   stay as they were left.
; - The camera follows the player both ways. Columns that come back into view
;   from either side are drawn from the copy, two at a time, with the game's
;   own drawing routines. Only columns never seen before go through the
;   game's level parser, as they always did.
; - Enemies placed in the level data remember whether they left the screen
;   or were defeated. Those that left come back when the camera returns to
;   where they were placed; defeated ones stay gone. Piranha plants come from
;   the pipes and not from the enemy data, so they have a list of their own.
;   Springboards and the flags at the end, which the game also makes while
;   it draws the level, use the same list.
; - Optional rules, picked on the title screen with Left and Right: carry
;   shells (as in SMB3), and points that go up to 1-ups with a star.
; - A vine that leaves the screen is put back when it comes into view again.

.setcpu "6502"
.macpack longbranch
.export T_Core, T_Upd, T_Scroll, T_AreaInit, T_Spawn, T_Group, T_TooFar, T_Vine, Init
.export T_Enemy, T_Kick, T_Star, T_Menu
.import __WRAMCODE_LOAD__, __WRAMCODE_RUN__

; ------------------------------------------------------------ game RAM
; (names as in the well-known SMB1 disassembly)
TempA               = $00
ObjectOffset        = $08
FrameCounter        = $09
A_B_Buttons         = $0A
GameEngineSubroutine = $0E
Player_State        = $1D
PlayerFacingDir     = $33       ; 1 right, 2 left
Enemy_Y_Speed       = $A0
Player_Y_HighPos    = $B5
Player_Y_Position   = $CE
Square1SoundQueue   = $FF
FloateyNum_Control  = $0110
ShellChainCounter   = $0125
VRAM_Buffer1_Offset = $0300
VRAM_Buffer1        = $0301
Player_SprAttrib    = $03C4
Enemy_SprAttrib     = $03C5
Enemy_CollisionBits = $0491
SavedJoypad1Bits    = $06FC
SavedJoypad2Bits    = $06FD
CrouchingFlag       = $0714
TimerControl        = $0747
PlayerSize          = $0754     ; 0 big, 1 small
OperMode            = $0770
VRAM_Buffer_AddrCtrl = $0773
StarInvincibleTimer = $079F
DemoTimer           = $07A2
EnemyIntervalTimer  = $0796
Left_Right_Buttons  = $0C
Enemy_Flag          = $0F       ; ,x  x = 0-5
Enemy_ID            = $16
Enemy_MovingDir     = $46
Enemy_State         = $1E
Player_X_Speed      = $57
Enemy_X_Speed       = $58
Player_PageLoc      = $6D
Enemy_PageLoc       = $6E
Player_X_Position   = $86
Enemy_X_Position    = $87
Enemy_Y_HighPos     = $B6
Enemy_Y_Position    = $CF
AreaData            = $E7       ; pointer (past the 2-byte header)
EnemyData           = $E9       ; pointer
VRAM_Buffer2_Offset = $0340
VineFlagOffset      = $0398     ; vine pieces: 0 none, 1, 2 (top and bottom half)
VineHeight          = $0399
VineObjOffset       = $039A     ; ,y  their enemy slots (the first is always 5)
VineStart_Y_Position = $039D
Platform_X_Scroll   = $03A1
PiranhaPlantDownYPos = $0434
Jumpspring_FixedYPos = $58      ; ,x
BlockBufferColumnPos = $06A0
MetatileBuffer      = $06A1     ; 13 bytes
Player_X_Scroll     = $06FF
ScreenLeft_PageLoc  = $071A
ScreenRight_PageLoc = $071B
ScreenLeft_X_Pos    = $071C
ScreenRight_X_Pos   = $071D
AreaParserTaskNum   = $071F
CurrentNTAddr_High  = $0720
CurrentNTAddr_Low   = $0721
ScrollLock          = $0723
CurrentPageLoc      = $0725
CurrentColumnPos    = $0726
EnemyDataOffset     = $0739
EnemyObjectPageLoc  = $073A
EnemyObjectPageSel  = $073B
ScrollThirtyTwo     = $073D
HorizontalScroll    = $073F
Player_Pos_ForScroll = $0755
ScrollAmount        = $0775
Mirror_PPU_CTRL     = $0778
SideCollisionTimer  = $0785
ScrollIntervalTimer = $0795

; ------------------------------------------------------------ game code
MoveAllSpritesOffscreen = $8220
RenderAreaGraphics  = $88AE
RenderAttributeTables = $896A
AreaParserTaskHandler = $92B0
AreaParserCore      = $93FC
IncrementColumnPos  = $92DB
BlockBuffLowBounds  = $9504
ProcessEnemyRecord  = $C144     ; ProcessEnemyData past the frenzy check
InitEnemyObject     = $C226     ; Enemy_State = 0, then the init routine
InitGroupMember     = $C26C
InitPiranhaPlant    = $C787
EraseEnemyObject    = $C998
GetXOffscreenBits   = $F1F6
GetEnemyOffscreenBits = $F1AF
RelativeEnemyPosition = $F152
EnemyGfxHandler     = $E87D
GetEnemyBoundBox    = $E243
EnemiesCollision    = $DA33
ShellOrBlockDefeat  = $D795
GetAreaDataAddrs    = $9C22

; ------------------------------------------------------------ MMC3
MMC3_Select = $8000
MMC3_Data   = $8001
MMC3_Mirror = $A000
MMC3_WRAM   = $A001
MMC3_IRQOff = $E000

; ------------------------------------------------------------ work RAM
RecState  = $6200       ; per enemy-data offset: 0 not seen, 1 on screen,
                        ; 2 left the screen (can come back), 3 defeated
RecPage   = $6300       ; page and column of each enemy record
RecX      = $6400
MapBase   = $6500       ; 30 pages x 208 bytes = $1860, ends at $7D60
MAXPAGES  = 30
PlantPage = $7D60       ; piranha plants (and springboards and flags) that
PlantX    = $7D80       ; left the screen: where they were, and which kind
PlantY    = $7DA0
PlantID   = $7DC0
MAXPLANTS = 32
WArea     = $7E00       ; this area's data (the game reads it here)
WEnemy    = $7F00       ; and its enemy data
LEVEL_BANK = 3          ; where all the levels are kept (tools/build.py)

ST_ACTIVE  = 1
ST_DORMANT = 2
ST_DEAD    = 3
DORMMAX    = 64
RULE_HOLD  = 1          ; bits of Rules
RULE_STAR  = 2
RULES_AT_START = 0      ; what the title screen starts with (0-3)
ID_PIRANHA = $0D
ID_VINE    = $2F
ID_FLAG    = $30        ; flagpole's flag: always in slot 5
ID_STAR    = $31        ; castle's flag
ID_SPRING  = $32
MT_HIDDEN  = $08        ; the block the game hides under a vine you came in by
MT_MARK    = $3F        ; and how the copy notes it ($08 there is scenery)

.segment "WRAMVARS"
FarVec:     .res 2
Fpair:      .res 1      ; first column pair the level parser hasn't done
WinLo:      .res 1      ; column pairs held in the block buffer: WinLo..WinHi-1
WinHi:      .res 1
BackPair:   .res 1      ; the camera can't go left of this pair
NoBack:     .res 1      ; 1: two-way scrolling is off for this area
ScrollDir:  .res 1      ; this frame: 1 right, $FF left, 0 none
MapPair:    .res 1      ; pair being drawn from the copy
MapStep:    .res 1      ; frames of it left (0: none)
SlotPage:   .res 32     ; column held in each block-buffer slot ($FF none)
SlotCol:    .res 32
SlotRec:    .res 6      ; enemy record of each enemy slot ($FF none)
SlotID:     .res 6
DormCount:  .res 1
DormList:   .res DORMMAX
; scratch
tPage:      .res 1
tCol:       .res 1
tSlot:      .res 1
tLp:        .res 1
tWant:      .res 1
tMap:       .res 2      ; also used as zero-page-free scratch copies
tRec:       .res 1
tFree:      .res 1
SaveEDO:    .res 1
SaveEPL:    .res 1
SaveEPS:    .res 1
SaveSRX:    .res 1
SaveSRP:    .res 1
SaveOO:     .res 1
SaveCC:     .res 1
SaveNTL:    .res 1
SaveNTH:    .res 1
SaveTN:     .res 1
WinLeft:    .res 2      ; respawn window, page:x
WinRight:   .res 2
FTmp:       .res 1
PlantCount: .res 1
VineCnt:    .res 1      ; a vine that left the screen: its VineFlagOffset (0: none)
VineHgt:    .res 1
VineStart:  .res 1
VineY:      .res 1
VinePage:   .res 1
VineX:      .res 1
Rules:      .res 1      ; optional rules that are on
MenuPrev:   .res 1      ; title screen: Left/Right as of the last frame
MenuDraw:   .res 1      ; 1: the line with the rules has to be drawn
HeldSlot:   .res 1      ; slot of the shell being carried ($FF none)
HeldID:     .res 1
StarChain:  .res 1      ; enemies hit with this star (stops at 8)

; zero page we borrow (the game's own scratch bytes)
ZP_MAP = $04            ; pointer into the copy
ZP_BB  = $06            ; pointer into the block buffer

; ------------------------------------------------------------ code run from work RAM
.segment "WRAMCODE"

SwapIn:     pha
            lda #7
            sta MMC3_Select
            lda #2
            sta MMC3_Data
            pla
            rts

SwapOut:    php
            pha
            lda #7
            sta MMC3_Select
            lda #1
            sta MMC3_Data
            pla
            plp
            rts

; game code with the game's own $A000 bank, called from here
FarCall:    jsr SwapOut
            jsr FarJump
            jmp SwapIn
FarJump:    jmp (FarVec)

; A = byte Y of the enemy data (which can be in the game's $A000 bank)
ReadED:     jsr SwapOut
            lda (EnemyData),y
            jmp SwapIn

; the hooks the game calls (tools/build.py puts these addresses in)
T_Init:     lda #7              ; end of Init: back to the game's bank
            sta MMC3_Select
            lda #1
            sta MMC3_Data
            jmp MoveAllSpritesOffscreen   ; what the hook replaced in Start

T_Core:     jsr SwapIn          ; AreaParserTasks: parse a column
            jsr CoreHook
            jmp SwapOut

T_Upd:      jsr SwapIn          ; UpdScrollVar after its VRAM check
            jsr NewUpd
            jmp SwapOut

T_Scroll:   jsr SwapIn          ; ScrollHandler
            jsr NewScroll
            jmp SwapOut

; InitializeArea: in place of lda #$0b / sta ColumnSets / jsr GetAreaDataAddrs.
; The levels live in bank 3: read the area's pointers and header from there,
; and copy its area and enemy data (256 bytes each, all the game's 8-bit
; offsets can reach) to work RAM, where the game reads them from then on.
T_AreaInit: lda #$0b
            sta $071e           ; ColumnSets
            lda #7
            sta MMC3_Select
            lda #LEVEL_BANK
            sta MMC3_Data
            jsr GetAreaDataAddrs
            ldy #0
@a:         lda (AreaData),y
            sta WArea,y
            iny
            bne @a
@e:         lda (EnemyData),y
            sta WEnemy,y
            iny
            bne @e
            lda #<WArea
            sta AreaData
            lda #>WArea
            sta AreaData+1
            lda #<WEnemy
            sta EnemyData
            lda #>WEnemy
            sta EnemyData+1
            jsr SwapIn
            jsr AreaInitHook
            jmp SwapOut

T_Spawn:    jsr InitEnemyObject ; ProcessEnemyData spawned an enemy
            jsr SwapIn
            jsr SpawnRec
            jmp SwapOut

T_Group:    jsr InitGroupMember ; one enemy of a group
            jsr SwapIn
            jsr SpawnRec
            jmp SwapOut

T_TooFar:   jsr SwapIn          ; OffscreenBoundsCheck erases an enemy
            jsr TooFarRec
            jsr SwapOut
            bcs @keep
            jmp EraseEnemyObject
@keep:      rts

T_Vine:     jsr SwapIn          ; VineObjectHandler erases a vine off screen
            jsr VineGone        ; (keeps X and Y)
            jsr SwapOut
            jmp EraseEnemyObject

T_Enemy:    cpx HeldSlot        ; RunNormalEnemies: is it the shell he carries?
            beq @held
            lda #0
            sta Enemy_SprAttrib,x
            rts
@held:      jsr SwapIn
            jsr HeldShell
            jmp SkipRest

T_Kick:     jsr SwapIn          ; the player touches a shell: kick or pick up
            jsr KickHook
SkipRest:   jsr SwapOut         ; carry set: the game's routine is done here
            bcc @go
            pla
            pla
@go:        rts

T_Star:     jsr SwapIn          ; an enemy touched with the star on
            jsr StarHit
            jmp SwapOut

T_Menu:     jsr SwapIn          ; GameMenuRoutine, each frame
            jsr MenuHook
            jmp SwapOut

.macro FAR addr
            lda #<addr
            sta FarVec
            lda #>addr
            sta FarVec+1
            jsr FarCall
.endmacro

; ------------------------------------------------------------ entry: set up the cartridge
.segment "ENTRY"
; Start ($803C) switches this bank in and JSRs here.
Init:       lda #$0f            ; the two stores the hook replaced
            sta $4015
            lda #$06
            sta $2001
            ldx #0              ; CHR as one plain 8 KB, R6 = bank 0
@regs:      stx MMC3_Select
            lda MMC3Regs,x
            sta MMC3_Data
            inx
            cpx #7
            bne @regs
            lda #0
            sta MMC3_Mirror     ; vertical mirroring, like the original
            sta MMC3_IRQOff     ; no IRQs
            lda #$80
            sta MMC3_WRAM       ; work RAM on
            ldx #0
@copy:      lda __WRAMCODE_LOAD__,x
            sta __WRAMCODE_RUN__,x
            inx
            bne @copy
            lda #1
            sta NoBack          ; until an area starts
            lda #RULES_AT_START
            sta Rules
            lda #0
            sta MenuPrev
            sta StarChain
            lda #$ff
            sta HeldSlot
            jmp T_Init

MMC3Regs:   .byte 0, 2, 4, 5, 6, 7, 0

.segment "CODE"

; ------------------------------------------------------------ area start
AreaInitHook:
            lda #0
            sta PlantCount
            sta VineCnt
            lda #$ff
            sta HeldSlot
            lda #1
            sta MenuDraw        ; (only the title screen looks at it)
            lda ScreenLeft_PageLoc
            cmp #MAXPAGES
            lda #0
            rol a               ; 1 when the area starts past what the copy holds
            sta NoBack
            lda ScreenLeft_PageLoc
            asl a
            asl a
            asl a
            sta BackPair
            sta WinLo
            sta WinHi
            sta Fpair
            lda #$ff
            ldx #31
@slots:     sta SlotPage,x
            dex
            bpl @slots
            lda NoBack
            bne @noPre
            lda ScreenLeft_PageLoc
            beq @noPre
            jsr PreBuild        ; came in past page 0 (pipe exit, halfway point)
            lda #0
            sta BackPair
@noPre:     jsr ResetEnemyRecords
            lda NoBack
            bne @noEn
            lda BackPair
            bne @noEn
            lda ScreenLeft_PageLoc
            beq @noEn
            jsr PreEnemies      ; and the enemies there wait to be met
@noEn:      lda #0
            sta ScrollDir
            sta MapStep
            rts

; Enemies on the pages before the start page: the game skips them. List them
; as dormant so they come in from the left edge when you walk back.
PreEnemies: lda #0
            sta tPage
            tay
@loop:      lda WEnemy,y
            cmp #$ff
            beq @done
            and #$0f
            sta tCol            ; row
            cmp #$0f            ; page skip
            bne @np
            lda WEnemy+1,y
            and #$3f
            sta tPage
            iny
            iny
            jmp @loop
@np:        lda WEnemy+1,y      ; bit 7: this one is on the next page
            bpl @pg
            inc tPage
@pg:        lda tPage
            cmp ScreenLeft_PageLoc
            bcs @done           ; from here on the game places them itself
            lda tCol
            cmp #$0e            ; pipe destination: three bytes, no enemy
            bne @en
            iny
            iny
            iny
            jmp @loop
@en:        lda WEnemy+1,y
            and #$3f
            tax
            lda Comeback,x
            and #1
            beq @next
            ldx DormCount
            cpx #DORMMAX
            bcs @done
            tya
            sta DormList,x
            inc DormCount
            lda #ST_DORMANT
            sta RecState,y
            lda tPage
            sta RecPage,y
            lda WEnemy,y
            and #$f0
            sta RecX,y
@next:      iny
            iny
            jmp @loop
@done:      rts

; ------------------------------------------------------------ pages before the start
; When an area starts at a later page, the game never draws the pages before
; it. Run the level parser over them now, into the copy only, then put back
; everything the parser touched so the game goes on as if nothing happened.
; The enemy record tables are free here (ResetEnemyRecords comes after), so
; they hold the saved bytes.
SaveZP   = $6300        ; $0000-$00FF
Save07   = $6400        ; $0700-$077F
Save03   = $6480        ; $0300-$032D (VRAM buffer: warp zone text)
Save04   = $64B0        ; $046A-$047C
Save06   = $64C8        ; $06A0-$06AE
SaveOdd  = $64D8        ; $06BC $06CD $06D6 $010D

PreBuild:   ldx #0
@z:         lda $00,x
            sta SaveZP,x
            inx
            bne @z
            ldx #$7f
@s7:        lda $0700,x
            sta Save07,x
            dex
            bpl @s7
            ldx #$2d
@s3:        lda $0300,x
            sta Save03,x
            dex
            bpl @s3
            ldx #$12
@s4:        lda $046A,x
            sta Save04,x
            dex
            bpl @s4
            ldx #$0e
@s6:        lda $06A0,x
            sta Save06,x
            dex
            bpl @s6
            lda $06BC
            sta SaveOdd
            lda $06CD
            sta SaveOdd+1
            lda $06D6
            sta SaveOdd+2
            lda $010D
            sta SaveOdd+3
            ; the parser from the start of the area
            lda #0
            sta CurrentPageLoc
            sta CurrentColumnPos
            sta BlockBufferColumnPos
            ldx #$0a
@c:         sta $0728,x         ; backloading off, offsets and buffers clear
            dex
            bpl @c
            ldx #4
@c2:        sta $0734,x         ; staircase, ledge state
            dex
            bpl @c2
            lda #$ff
            sta $0730
            sta $0731
            sta $0732
@col:       lda CurrentPageLoc
            cmp Save07+$1A      ; the page the game starts on
            beq @done
            sta tPage
            lda CurrentColumnPos
            sta tCol
            FAR AreaParserCore
            jsr PrePlants
            jsr MapPointer
            ldx #0
            ldy #0
@st:        lda MetatileBuffer,x
            sta (ZP_MAP),y
            tya
            clc
            adc #16
            tay
            inx
            cpx #13
            bne @st
            jsr IncrementColumnPos
            jmp @col
@done:      ; the block buffer held only these columns: clear it
            lda #0
            tax
@bb:        sta $0500,x
            sta $05A0,x
            inx
            bne @bb
            ; put everything back
            ldx #0
@rz:        lda SaveZP,x
            sta $00,x
            inx
            bne @rz
            ldx #$7f
@r7:        lda Save07,x
            sta $0700,x
            dex
            bpl @r7
            ldx #$2d
@r3:        lda Save03,x
            sta $0300,x
            dex
            bpl @r3
            ldx #$12
@r4:        lda Save04,x
            sta $046A,x
            dex
            bpl @r4
            ldx #$0e
@r6:        lda Save06,x
            sta $06A0,x
            dex
            bpl @r6
            lda SaveOdd
            sta $06BC
            lda SaveOdd+1
            sta $06CD
            lda SaveOdd+2
            sta $06D6
            lda SaveOdd+3
            sta $010D
            rts

; plants in the pipes the parser just made: into the list, out of the slots
PrePlants:  ldx #4
@s:         lda Enemy_Flag,x
            beq @n
            jsr IsPlant
            bne @n
            jsr StashPlant
            jsr EraseEnemyObject
@n:         dex
            bpl @s
            rts

ResetEnemyRecords:
            lda #$ff
            ldx #5
@s:         sta SlotRec,x
            dex
            bpl @s
            lda #0
            sta DormCount
            tax
@r:         sta RecState,x
            inx
            bne @r
            rts

; ------------------------------------------------------------ the level parser does a column
; Called in place of AreaParserCore from AreaParserTasks, for the column at
; CurrentPageLoc/CurrentColumnPos (always the first one not parsed yet).
CoreHook:
            lda CurrentPageLoc
            sta tPage
            lda CurrentColumnPos
            sta tCol
            lda BlockBufferColumnPos
            sta tSlot
            ; castle loops send the parser four pages back: follow it
            jsr PairOfTarget
            cmp Fpair
            bcs @noLoop
            jsr Rebase
@noLoop:
            jsr EvictSlot
            FAR AreaParserCore  ; (level data can be in the game's $A000 bank)
            lda tPage
            cmp #MAXPAGES
            bcs @far
            jsr MapPointer
            ldx #0
            ldy #0
@st:        lda MetatileBuffer,x
            sta (ZP_MAP),y
            tya
            clc
            adc #16
            tay
            inx
            cpx #13
            bne @st
            ldx tSlot
            lda tPage
            sta SlotPage,x
            lda tCol
            sta SlotCol,x
            jmp @done
@far:       lda #1              ; past 30 pages: no going back here
            sta NoBack
@done:
            lda tCol
            and #1
            beq @x
            jsr PairOfTarget    ; second column of a pair: the pair is done
            clc
            adc #1
            sta Fpair
            sta WinHi
            sec
            sbc WinLo
            cmp #17
            bcc @x
            lda WinHi
            sec
            sbc #16
            sta WinLo
@x:         rts

; A = pair number of tPage/tCol
PairOfTarget:
            lda tCol
            lsr a
            sta FTmp
            lda tPage
            asl a
            asl a
            asl a
            ora FTmp
            rts

; the parser was sent back (A = its pair): move everything back with it
Rebase:     sta FTmp
            lda Fpair
            sec
            sbc FTmp            ; pairs moved back
            pha
            sta tWant           ; a pair being drawn from the copy moves too
            lda MapPair
            sec
            sbc tWant
            sta MapPair
            bcs @mp
            lda #0              ; (it was left of page 0: drop it)
            sta MapStep
@mp:        pla
            pha
            lsr a
            lsr a
            lsr a
            sta tLp             ; pages moved back
            pla
            sta tWant
            lda Fpair
            sec
            sbc tWant
            sta Fpair
            lda WinHi
            sec
            sbc tWant
            sta WinHi
            lda WinLo
            sec
            sbc tWant
            bcs @lo
            lda #0
@lo:        sta WinLo
            sta BackPair
            ldx #31
@sl:        stx tSlot
            lda SlotPage,x
            cmp #$ff
            beq @n
            cmp #MAXPAGES
            bcs @drop
            sta tPage           ; old page (the copy holds the column there)
            lda SlotCol,x
            sta tCol
            jsr MapPointer
            lda ZP_MAP
            sta ZP_BB
            lda ZP_MAP+1
            sta ZP_BB+1
            lda tPage
            sec
            sbc tLp
            sta tPage           ; new page
            ldx tSlot
            sta SlotPage,x
            bcc @drop           ; (would be below page 0)
            jsr MapPointer
            ldy #0
@cp:        lda (ZP_BB),y
            sta (ZP_MAP),y
            tya
            clc
            adc #16
            tay
            cpy #208
            bcc @cp
            jmp @n
@drop:      lda #$ff
            sta SlotPage,x
@n:         ldx tSlot
            dex
            bpl @sl
            lda #0              ; the parser makes the pipes' plants again
            sta PlantCount
            jmp ResetEnemyRecords

; ------------------------------------------------------------ copy <-> block buffer
; ZP_MAP = copy of column tCol of page tPage (row 0)
MapPointer: ldx tPage
            lda PageLo,x
            clc
            adc tCol
            sta ZP_MAP
            lda PageHi,x
            adc #0
            sta ZP_MAP+1
            rts

; ZP_BB = block buffer slot X (row 0)
BBPointer:  txa
            and #$0f
            sta ZP_BB
            lda #$05
            sta ZP_BB+1
            txa
            and #$10
            beq @one
            lda ZP_BB
            clc
            adc #$d0
            sta ZP_BB
@one:       rts

; Before slot tSlot gets column tPage/tCol: if it holds another column, put
; that column's block-buffer state (used blocks, taken coins...) in the copy.
EvictSlot:  ldx tSlot
            lda SlotPage,x
            cmp #$ff
            beq @none
            cmp tPage
            bne @evict
            lda SlotCol,x
            cmp tCol
            beq @none
@evict:     lda SlotPage,x
            cmp #MAXPAGES
            bcs @gone
            lda tPage           ; MapPointer works on tPage/tCol
            pha
            lda tCol
            pha
            lda SlotPage,x
            sta tPage
            lda SlotCol,x
            sta tCol
            jsr MapPointer
            ldx tSlot
            jsr BBPointer
            pla
            sta tCol
            pla
            sta tPage
            ldy #0
@row:       lda (ZP_MAP),y
            jsr Filter
            cmp (ZP_BB),y
            beq @same
            lda (ZP_BB),y
            cmp #MT_HIDDEN
            bne @put
            lda #MT_MARK
@put:       sta (ZP_MAP),y
@same:      tya
            clc
            adc #16
            tay
            cpy #208
            bcc @row
@gone:      ldx tSlot
            lda #$ff
            sta SlotPage,x
@none:      rts

; A = what the block buffer holds for metatile A (as AreaParserCore does)
Filter:     sta FTmp
            stx tFree
            lsr a
            lsr a
            lsr a
            lsr a
            lsr a
            lsr a
            tax
            lda FTmp
            cmp BlockBuffLowBounds,x
            bcs @k
            lda #0
@k:         ldx tFree
            rts

; Draw column pair MapPair from the copy into the block buffer and name
; tables, a tile column a frame and the attributes after, as the game's own
; column sets do (so the screen update fits in vertical blank).
StartPair:  sta MapPair
            lda #5
            sta MapStep
MapStepRun: lda MapPair
            lsr a
            lsr a
            lsr a
            sta tPage
            lda MapPair
            and #7
            asl a
            sta tCol
            lda CurrentColumnPos
            sta SaveCC
            lda CurrentNTAddr_Low
            sta SaveNTL
            lda CurrentNTAddr_High
            sta SaveNTH
            lda AreaParserTaskNum
            sta SaveTN
            lda #0
            sta VRAM_Buffer2_Offset
            lda tPage
            cmp #MAXPAGES
            bcs @end
            ldx MapStep
            cpx #3              ; steps 3 and 2: the pair's second column
            beq @second
            cpx #2
            bne @first
@second:    inc tCol
@first:     cpx #1
            beq @attr
            lda tCol            ; name table address of the left tile column
            sta CurrentColumnPos
            asl a
            ora #$80
            sta CurrentNTAddr_Low
            lda tPage
            and #1
            asl a
            asl a
            ora #$20
            sta CurrentNTAddr_High
            txa                 ; steps 5 and 3: get the column, left tiles
            and #1
            beq @right
            jsr PrepColumn
            lda #1
            sta AreaParserTaskNum
            jsr RenderAreaGraphics
            jmp @end
@right:     inc CurrentNTAddr_Low   ; steps 4 and 2: right tiles
            lda #2
            sta AreaParserTaskNum
            jsr RenderAreaGraphics
            jmp @end
@attr:      lda tCol            ; step 1: attributes (address just past the pair)
            asl a
            clc
            adc #$84
            sta CurrentNTAddr_Low
            lda tPage
            and #1
            asl a
            asl a
            ora #$20
            sta CurrentNTAddr_High
            lda CurrentNTAddr_Low
            and #$1f
            bne @na
            lda #$80
            sta CurrentNTAddr_Low
            lda CurrentNTAddr_High
            eor #4
            sta CurrentNTAddr_High
@na:        jsr RenderAttributeTables
@end:       lda SaveCC
            sta CurrentColumnPos
            lda SaveNTL
            sta CurrentNTAddr_Low
            lda SaveNTH
            sta CurrentNTAddr_High
            lda SaveTN
            sta AreaParserTaskNum
            dec MapStep
            rts

; column tPage/tCol from the copy into MetatileBuffer and its block-buffer slot
PrepColumn: lda tPage
            and #1
            asl a
            asl a
            asl a
            asl a
            ora tCol
            sta tSlot
            jsr EvictSlot
            jsr MapPointer
            ldx tSlot
            jsr BBPointer
            ldx #0
            ldy #0
@row:       lda (ZP_MAP),y
            cmp #MT_MARK
            bne @plain
            lda #0              ; the hidden block: there, but not drawn
            sta MetatileBuffer,x
            lda #MT_HIDDEN
            bne @bb
@plain:     sta MetatileBuffer,x
            jsr Filter
@bb:        sta (ZP_BB),y
            tya
            clc
            adc #16
            tay
            inx
            cpx #13
            bne @row
            ldx tSlot
            lda tPage
            sta SlotPage,x
            lda tCol
            sta SlotCol,x
            rts

; ------------------------------------------------------------ once a frame
; In place of UpdScrollVar's column-set logic (its VRAM check stays).
NewUpd:     jsr EnemyUpkeep
            jsr RuleUpkeep
            lda FrameCounter    ; these two take turns, to save time
            lsr a
            bcs @odd
            jsr VineUpkeep
            jmp @up
@odd:       jsr PlantUpkeep
@up:
            ; a castle loop sends the parser (and the screen) four pages back:
            ; follow it at once, before drawing anything else
            lda CurrentPageLoc
            sta tPage
            lda CurrentColumnPos
            sta tCol
            jsr PairOfTarget    ; (mid-set it can be one pair behind Fpair)
            clc
            adc #2
            cmp Fpair
            bcs @same
            sbc #1              ; (carry clear: subtracts 2)
            jsr Rebase
@same:      lda AreaParserTaskNum
            beq @idle
            FAR AreaParserTaskHandler   ; a set of the parser's in progress
            rts
@idle:      lda MapStep
            beq @decide
            jmp MapStepRun      ; a pair from the copy in progress
@decide:    lda NoBack
            jne @plain
            ; tLp = pair at the screen's left edge. Pairs count mod 256. An
            ; area can have up to 240 of them (8-1 goes well past 128), so
            ; they aren't signed numbers. After a castle loop the game's own
            ; page numbers for the screen go below zero ($E0 and up).
            lda ScreenLeft_X_Pos
            lsr a
            lsr a
            lsr a
            lsr a
            lsr a
            sta FTmp
            lda ScreenLeft_PageLoc
            asl a
            asl a
            asl a
            ora FTmp
            sta tLp
            clc
            adc #12
            sta tWant
            lda WinHi           ; WinHi < tLp+12: a pair to draw on the right
            sec
            sbc tWant           ; (never 128 or more apart: the sign of the
            bpl @back           ; difference mod 256 tells)
            lda WinHi
            cmp Fpair
            beq @parse
            jsr StartPair       ; forward over pairs seen before
            inc WinHi
            lda WinHi
            sec
            sbc WinLo
            cmp #17
            bcc @r
            inc WinLo
@r:         rts
@parse:     lda #0              ; a new pair: the game's parser
            sta VRAM_Buffer2_Offset
            lda ScreenLeft_X_Pos    ; (kept for the 30-page fallback)
            and #$1f
            sta ScrollThirtyTwo
            FAR AreaParserTaskHandler
            rts
@back:      lda ScreenLeft_PageLoc  ; tWant = max(tLp-4, BackPair)
            cmp #$e0            ; page below zero (castle loop)
            bcs @min
            lda tLp
            sec
            sbc #4
            bcc @min
            cmp BackPair
            bcs @b2
@min:       lda BackPair
@b2:        cmp WinLo           ; WinLo > tWant: a pair to draw on the left
            bcs @r
            dec WinLo
            lda WinLo
            jsr StartPair
            lda WinHi
            sec
            sbc WinLo
            cmp #17
            bcc @r
            dec WinHi
            rts
; areas past 30 pages: the original rule (a new set every 32 pixels)
@plain:     lda ScrollThirtyTwo
            cmp #$20
            bmi @r
            sbc #$20
            sta ScrollThirtyTwo
            jmp @parse

; ------------------------------------------------------------ the camera
; In place of ScrollHandler.
NewScroll:  lda Player_X_Scroll
            clc
            adc Platform_X_Scroll
            sta Player_X_Scroll
            lda #0
            sta ScrollDir
            lda ScrollLock
            bne @none
            lda SideCollisionTimer
            bne @none
            lda Player_X_Scroll
            beq @none
            bmi @left
            ; right: as the original
            lda Player_Pos_ForScroll
            cmp #$50
            bcc @none
            ldy Player_X_Scroll
            cpy #2
            bcc @r1
            dey
@r1:        lda Player_Pos_ForScroll
            cmp #$70
            jcc ScrollRight
            ldy Player_X_Scroll
            jmp ScrollRight
@none:      lda #0
            sta ScrollAmount
            jmp KeepOnScreen
@left:      ; walking left the camera keeps Mario near x $80, so you see as
            ; far ahead as when walking right: it starts to follow at $A0,
            ; keeps pace below $90 and gains a pixel a frame below $80
            lda NoBack
            bne @none
            lda Player_Pos_ForScroll
            cmp #$a0
            bcs @none
            lda Player_X_Scroll
            eor #$ff
            clc
            adc #1
            tay
            cpy #2
            bcc @l1
            dey
@l1:        lda Player_Pos_ForScroll
            cmp #$90
            bcs @l2
            lda Player_X_Scroll
            eor #$ff
            clc
            adc #1
            tay
            lda Player_Pos_ForScroll
            cmp #$80
            bcs @l2
            iny
@l2:        ; no further left than BackPair
            sty FTmp
            lda BackPair
            and #7
            asl a
            asl a
            asl a
            asl a
            asl a
            sta tMap            ; BackPair in pixels: page tMap+1, x tMap
            lda BackPair
            lsr a
            lsr a
            lsr a
            sta tMap+1
            lda ScreenLeft_PageLoc
            cmp #$e0            ; page below zero (castle loop): no room
            bcs @noroom
            lda ScreenLeft_X_Pos
            sec
            sbc tMap
            tax                 ; room, low byte
            lda ScreenLeft_PageLoc
            sbc tMap+1
            bcc @none           ; (already left of it)
            bne @room           ; a page or more of room
            cpx FTmp
            bcs @room
            stx FTmp            ; less room than the step
@room:      ldy FTmp
            bne @go
@noroom:    jmp @none
@go:
            ; scroll left by Y
            sty FTmp
            lda ScreenLeft_X_Pos
            sec
            sbc FTmp
            sta ScreenLeft_X_Pos
            sta HorizontalScroll
            lda ScreenLeft_PageLoc
            sbc #0
            sta ScreenLeft_PageLoc
            lda #0              ; the game reads it as a step to the right
            sta ScrollAmount
            lda #$ff
            sta ScrollDir
            jmp ScrollCommon

ScrollRight:
            tya
            sta ScrollAmount
            clc
            adc ScrollThirtyTwo
            sta ScrollThirtyTwo
            tya
            clc
            adc ScreenLeft_X_Pos
            sta ScreenLeft_X_Pos
            sta HorizontalScroll
            lda ScreenLeft_PageLoc
            adc #0
            sta ScreenLeft_PageLoc
            lda #1
            sta ScrollDir
ScrollCommon:
            lda ScreenLeft_PageLoc
            and #1
            sta TempA
            lda Mirror_PPU_CTRL
            and #%11111110
            ora TempA
            sta Mirror_PPU_CTRL
            lda ScreenLeft_X_Pos        ; GetScreenPosition
            clc
            adc #$ff
            sta ScreenRight_X_Pos
            lda ScreenLeft_PageLoc
            adc #0
            sta ScreenRight_PageLoc
            lda #8
            sta ScrollIntervalTimer

; the player stays inside the screen (as the end of the original)
KeepOnScreen:
            ldx #0
            jsr GetXOffscreenBits
            sta TempA
            ldy #0
            asl a
            bcs @keep
            iny
            lda TempA
            and #%00100000
            beq @plat
@keep:      lda ScreenLeft_X_Pos,y
            sec
            sbc EdgeSub,y
            sta Player_X_Position
            lda ScreenLeft_PageLoc,y
            sbc #0
            sta Player_PageLoc
            lda Left_Right_Buttons
            cmp EdgeButton,y
            bne @plat
            lda #0
            sta Player_X_Speed
@plat:      lda #0
            sta Platform_X_Scroll
            rts

EdgeSub:    .byte $00, $10
EdgeButton: .byte $01, $02

; ------------------------------------------------------------ enemies
; X = enemy slot just set up from enemy record EnemyDataOffset
SpawnRec:   cpx #5
            bcs @x
            ldy SlotRec,x       ; an enemy still marked here was defeated
            cpy #$ff
            beq @new
            lda RecState,y
            cmp #ST_ACTIVE
            bne @new
            lda #ST_DEAD
            sta RecState,y
@new:       ldy EnemyDataOffset
            lda #ST_ACTIVE
            sta RecState,y
            lda EnemyObjectPageLoc
            sta RecPage,y
            jsr ReadED          ; column, as placed in the level
            and #$f0
            sta RecX,y
            tya
            sta SlotRec,x
            lda Enemy_ID,x
            sta SlotID,x
@x:         rts

; X = enemy slot OffscreenBoundsCheck is about to erase. Carry set: keep it.
TooFarRec:  stx tFree
            lda Enemy_ID,x
            cmp #ID_FLAG        ; the flagpole's flag stays put
            beq @keep
            cpx #5
            bcs @erase
            ldy SlotRec,x
            cpy #$ff
            beq @plant
            lda #$ff
            sta SlotRec,x
            lda RecState,y
            cmp #ST_ACTIVE
            bne @erase
            iny                 ; kind of enemy, from the level data
            jsr ReadED
            dey
            and #$3f
            tax
            lda Comeback,x
            and #1
            beq @dead
            lda #ST_DORMANT
            sta RecState,y
            ldx DormCount
            cpx #DORMMAX
            bcs @erase
            tya
            sta DormList,x
            inc DormCount
@erase:     ldx tFree
            clc
            rts
@dead:      lda #ST_DEAD
            sta RecState,y
            jmp @erase
@plant:     jsr IsPlant         ; not from the enemy data: a pipe's plant?
            bne @erase
            jsr StashPlant
            jmp @erase
@keep:      sec
            rts

; once a frame: notice defeated enemies, bring back ones the camera returns to
EnemyUpkeep:
            ldx #4
@scan:      ldy SlotRec,x
            cpy #$ff
            beq @next
            lda Enemy_Flag,x
            beq @gone
            lda Enemy_ID,x
            cmp SlotID,x
            beq @next
@gone:      lda RecState,y
            cmp #ST_ACTIVE
            bne @clr
            lda #ST_DEAD
            sta RecState,y
@clr:       lda #$ff
            sta SlotRec,x
@next:      dex
            bpl @scan
            lda NoBack
            jne @out
            lda DormCount
            beq @out
            lda ScrollDir
            beq @out
            bmi @leftWin
            ; right side: ScreenRight+1 .. +48
            lda ScreenRight_X_Pos
            clc
            adc #1
            sta WinLeft
            lda ScreenRight_PageLoc
            adc #0
            sta WinLeft+1
            lda ScreenRight_X_Pos
            clc
            adc #48
            sta WinRight
            lda ScreenRight_PageLoc
            adc #0
            sta WinRight+1
            jmp @find
@leftWin:   lda ScreenLeft_X_Pos      ; ScreenLeft-48 .. -1
            sec
            sbc #48
            sta WinLeft
            lda ScreenLeft_PageLoc
            sbc #0
            sta WinLeft+1
            lda ScreenLeft_X_Pos
            sec
            sbc #1
            sta WinRight
            lda ScreenLeft_PageLoc
            sbc #0
            sta WinRight+1
@find:      ldx DormCount
@each:      dex
            bmi @out
            ldy DormList,x
            lda RecX,y          ; record >= WinLeft ?
            cmp WinLeft
            lda RecPage,y
            sbc WinLeft+1
            bcc @each
            lda WinRight        ; WinRight >= record ?
            cmp RecX,y
            lda WinRight+1
            sbc RecPage,y
            bcc @each
            ; one comes back this frame, if an enemy slot is free
            stx tFree           ; its place in the list
            ldx #4
@slot:      lda Enemy_Flag,x
            beq @got
            dex
            bpl @slot
@out:       rts
@got:       sty tRec
            ldy tFree           ; take it off the list
            dec DormCount
            lda DormCount
            tay
            lda DormList,y
            ldy tFree
            sta DormList,y
            jmp Respawn

; bring back enemy record tRec into free slot X
Respawn:    lda EnemyDataOffset
            sta SaveEDO
            lda EnemyObjectPageLoc
            sta SaveEPL
            lda EnemyObjectPageSel
            sta SaveEPS
            lda ScreenRight_X_Pos
            sta SaveSRX
            lda ScreenRight_PageLoc
            sta SaveSRP
            lda ObjectOffset
            sta SaveOO
            ldy tRec
            sty EnemyDataOffset
            lda #0
            sta RecState,y
            lda RecPage,y
            sta EnemyObjectPageLoc
            lda #1
            sta EnemyObjectPageSel
            lda RecX,y          ; the parser places enemies that are between
            sec                 ; the right edge and 48 pixels past it:
            sbc #$10            ; pretend the right edge is just before this one
            sta ScreenRight_X_Pos
            lda RecPage,y
            sbc #0
            sta ScreenRight_PageLoc
            stx ObjectOffset
            stx tFree
            FAR ProcessEnemyRecord
            lda SaveEDO
            sta EnemyDataOffset
            lda SaveEPL
            sta EnemyObjectPageLoc
            lda SaveEPS
            sta EnemyObjectPageSel
            lda SaveSRX
            sta ScreenRight_X_Pos
            lda SaveSRP
            sta ScreenRight_PageLoc
            lda SaveOO
            sta ObjectOffset
            ; walkers that come back on the left walk toward the player
            lda ScrollDir
            bpl @done
            ldx #4
@face:      lda SlotRec,x
            cmp tRec
            bne @nf
            lda Enemy_ID,x
            tay
            lda Comeback,y
            and #2
            beq @nf
            lda Enemy_X_Speed,x
            bpl @nf
            eor #$ff
            clc
            adc #1
            sta Enemy_X_Speed,x
            lda #1
            sta Enemy_MovingDir,x
@nf:        dex
            bpl @face
@done:      rts

; ------------------------------------------------------------ piranha plants
; (and springboards and flags: what the game makes along with the level)
; Z set if slot X has something this list is for
IsPlant:    lda Enemy_ID,x
            cmp #ID_PIRANHA
            beq @x
            cmp #ID_FLAG
            beq @x
            cmp #ID_STAR
            beq @x
            cmp #ID_SPRING
@x:         rts

; X = enemy slot of a plant: remember its pipe, unless it's been defeated
; (keeps X; carry set if the list is full)
StashPlant: lda Enemy_State,x
            bne @ok
            ldy PlantCount
            cpy #MAXPLANTS
            bcs @x
            lda Enemy_PageLoc,x
            sta PlantPage,y
            lda Enemy_X_Position,x
            sta PlantX,y
            lda Enemy_ID,x
            sta PlantID,y
            cmp #ID_PIRANHA     ; (plants and springs move: keep the rest place)
            bne @np
            lda PiranhaPlantDownYPos,x
            jmp @y
@np:        cmp #ID_SPRING
            bne @ns
            lda Jumpspring_FixedYPos,x
            jmp @y
@ns:        lda Enemy_Y_Position,x
@y:         sta PlantY,y
            inc PlantCount
@ok:        clc
@x:         rts

; every other frame: plants a screen or more past the right edge give up their
; slot (the game only drops them on the left), and one whose pipe is in view
; again comes back, hidden in the pipe as when the game first makes it
PlantUpkeep:
            lda NoBack
            bne @out
            ldx #5
@far:       lda Enemy_Flag,x
            beq @nf
            jsr IsPlant
            bne @nf
            lda Enemy_X_Position,x
            cmp ScreenRight_X_Pos
            lda Enemy_PageLoc,x
            sbc ScreenRight_PageLoc
            beq @nf
            bmi @nf
            jsr StashPlant
            bcs @nf
            jsr EraseEnemyObject
@nf:        dex
            bpl @far
            lda ScreenLeft_X_Pos    ; the game drops plants 16 pixels left of
            sec                     ; the screen: bring them back from 14
            sbc #14
            sta WinLeft
            lda ScreenLeft_PageLoc
            sbc #0
            sta WinLeft+1
            ldy PlantCount
@each:      dey
            bmi @out
            lda PlantX,y
            sec
            sbc WinLeft
            sta FTmp
            lda PlantPage,y
            sbc WinLeft+1
            beq @in
            cmp #1              ; up to 48 pixels past the right edge
            bne @each
            lda FTmp
            cmp #62
            bcs @each
@in:        ldx #5
            lda PlantID,y
            cmp #ID_FLAG
            beq @slot5
            dex
@slot:      lda Enemy_Flag,x
            beq @got
            dex
            bpl @slot
@out:       rts
@slot5:     lda Enemy_Flag,x
            bne @each           ; (taken by a power-up for now)
@got:       lda PlantPage,y
            sta Enemy_PageLoc,x
            lda PlantX,y
            sta Enemy_X_Position,x
            lda PlantY,y
            sta Enemy_Y_Position,x
            lda #0
            sta Enemy_State,x
            lda #1
            sta Enemy_Y_HighPos,x
            sta Enemy_Flag,x
            lda PlantID,y
            sta Enemy_ID,x
            cpx #5
            bcs @s5
            lda #$ff
            sta SlotRec,x
@s5:
            stx tFree
            dec PlantCount      ; the last in the list takes its place
            ldx PlantCount
            lda PlantPage,x
            sta PlantPage,y
            lda PlantX,x
            sta PlantX,y
            lda PlantY,x
            sta PlantY,y
            lda PlantID,x
            sta PlantID,y
            ldx tFree
            lda Enemy_ID,x
            cmp #ID_PIRANHA
            bne @np
            jmp InitPiranhaPlant
@np:        cmp #ID_SPRING
            bne @nx
            lda Enemy_Y_Position,x
            sta Jumpspring_FixedYPos,x
@nx:        rts

; ------------------------------------------------------------ vines
; X = slot of a vine piece about to be erased because the vine left the
; screen. Slot 5 has the vine's position. (keeps X and Y)
VineGone:   cpx #5
            bne @x
            lda VineFlagOffset
            sta VineCnt
            lda VineHeight
            sta VineHgt
            lda VineStart_Y_Position
            sta VineStart
            lda Enemy_Y_Position+5
            sta VineY
            lda Enemy_PageLoc+5
            sta VinePage
            lda Enemy_X_Position+5
            sta VineX
@x:         rts

; every other frame: put it back when its place is on the screen again
VineUpkeep: lda VineCnt
            beq @x
            lda VineFlagOffset  ; (another vine, or a power-up in slot 5: wait)
            ora Enemy_Flag+5
            bne @x
            lda VineX
            sec
            sbc ScreenLeft_X_Pos
            lda VinePage
            sbc ScreenLeft_PageLoc
            bne @x
            lda VineCnt
            cmp #2
            bcc @one
            ldx #4              ; the bottom half needs a slot too
@slot:      lda Enemy_Flag,x
            beq @two
            dex
            bpl @slot
            rts                 ; (none free yet)
@two:       jsr @piece
            stx VineObjOffset+1
@one:       ldx #5
            jsr @piece
            stx VineObjOffset
            lda VineY
            sta Enemy_Y_Position+5
            lda VineStart
            sta VineStart_Y_Position
            lda VineHgt
            sta VineHeight
            lda VineCnt
            sta VineFlagOffset
            lda #0
            sta VineCnt
@x:         rts
@piece:     lda #ID_VINE
            sta Enemy_ID,x
            lda #1
            sta Enemy_Flag,x
            lda #0
            sta Enemy_State,x
            lda VinePage
            sta Enemy_PageLoc,x
            lda VineX
            sta Enemy_X_Position,x
            rts

; ------------------------------------------------------------ optional rules
; Title screen: Left and Right go through the rules. Returns with Y and A as
; the two instructions the hook replaced leave them.
MenuHook:   lda DemoTimer
            beq @draw           ; (the demo's playing)
            lda SavedJoypad1Bits
            ora SavedJoypad2Bits
            and #3
            cmp MenuPrev
            sta MenuPrev
            beq @draw
            tay
            lda Rules
            dey
            beq @right          ; 1: Right
            dey
            bne @draw           ; 2: Left
            sec
            sbc #1
            jmp @set
@right:     clc
            adc #1
@set:       and #3
            sta Rules
            lda #1
            sta MenuDraw
            lda #$18            ; hold off the demo, as Select does
            sta DemoTimer
@draw:      lda MenuDraw
            beq @x
            lda SavedJoypad1Bits    ; Select and B draw something themselves
            ora SavedJoypad2Bits
            and #$60
            ora VRAM_Buffer1_Offset
            ora VRAM_Buffer1
            ora VRAM_Buffer_AddrCtrl
            bne @x
            ldx #RuleTextLen-1
@head:      lda RuleText,x
            sta VRAM_Buffer1,x
            dex
            bpl @head
            lda Rules           ; x 12
            asl a
            adc Rules
            asl a
            asl a
            tay
            ldx #0
@name:      lda RuleNames,y
            sta VRAM_Buffer1+RuleTextLen,x
            iny
            inx
            cpx #12
            bne @name
            lda #0
            sta VRAM_Buffer1+RuleTextLen,x
            sta MenuDraw
            lda #RuleTextLen+12     ; (what the game adds goes after it)
            sta VRAM_Buffer1_Offset
@x:         ldy #0
            lda SavedJoypad1Bits
            rts

; once a frame
RuleUpkeep: lda StarInvincibleTimer
            bne @held
            sta StarChain       ; the next star starts over
@held:      ldx HeldSlot
            bmi @x
            lda Enemy_Flag,x    ; the game took it away (castle loop)
            beq @gone
            lda Enemy_ID,x
            cmp HeldID
            beq @x
@gone:      lda #$ff
            sta HeldSlot
@x:         rts

; X = enemy hit with the star on
StarHit:    jsr ShellOrBlockDefeat
            lda Rules
            and #RULE_STAR
            beq @x
            lda OperMode
            cmp #1
            bne @x
            ldy StarChain
            lda StarPoints,y    ; (over the points the game just gave)
            sta FloateyNum_Control,x
            cpy #8
            bcs @x
            inc StarChain
@x:         rts

; X = shell the player touches. Carry set: he picked it up.
KickHook:   lda Rules
            and #RULE_HOLD
            beq @kick
            lda OperMode
            cmp #1
            bne @kick
            lda HeldSlot
            bpl @kick           ; his hands are full
            bit A_B_Buttons     ; B
            bvc @kick
            lda Enemy_ID,x      ; koopas and buzzy beetles
            cmp #5
            bcs @kick
            stx HeldSlot
            sta HeldID
            lda Enemy_State,x   ; as if kicked: it takes out what it touches
            ora #$80
            sta Enemy_State,x
            lda #0
            sta ShellChainCounter,x
            sta Enemy_X_Speed,x
            sta Enemy_Y_Speed,x
            sec
            rts
@kick:      lda #8              ; the two instructions the hook replaced
            sta Square1SoundQueue
            clc
            rts

; X = the carried shell, in place of the game's routine for it (carry set)
HeldShell:  ldy GameEngineSubroutine
            lda HoldWhen,y
            jeq @drop           ; dead, on the flagpole...
            lda Player_State
            cmp #3
            jeq @drop           ; climbing
            jsr HoldPlace
            lda TimerControl    ; (all stands still: he's growing or shrinking)
            bne @show
            ldy GameEngineSubroutine
            cpy #8
            bne @show
            bit A_B_Buttons
            bvc @kick
            lda EnemyIntervalTimer,x
            bne @show
            ; it wakes up in his hands
            jsr OutOfWall
            lda #$ff
            sta HeldSlot
            lda #0
            sta Enemy_State,x
            lda Enemy_CollisionBits,x
            and #$fe
            sta Enemy_CollisionBits,x
            ldy PlayerFacingDir     ; and walks into him
            lda WakeDir-1,y
            sta Enemy_MovingDir,x
            lda WakeSpeed-1,y
            sta Enemy_X_Speed,x
            jmp @show
@kick:      jsr OutOfWall
            lda #$ff
            sta HeldSlot
            ldy PlayerFacingDir
            tya
            sta Enemy_MovingDir,x
            lda KickSpeed-1,y
            sta Enemy_X_Speed,x
            lda #0
            sta ShellChainCounter,x
            lda #8
            sta Square1SoundQueue
            lda Enemy_CollisionBits,x   ; he has to get clear of it before
            ora #1                      ; touching it counts again
            sta Enemy_CollisionBits,x
@show:      lda Player_SprAttrib    ; behind the pipe when he is
            and #$20
            sta Enemy_SprAttrib,x
            jsr GetEnemyOffscreenBits
            jsr RelativeEnemyPosition
            jsr EnemyGfxHandler
            jsr GetEnemyBoundBox
            cpx HeldSlot
            bne @x
            jsr EnemiesCollision
            lda ShellChainCounter,x ; it hit something: that's the end of both
            beq @x
            lda #$ff
            sta HeldSlot
            jsr ShellOrBlockDefeat
@x:         sec
            rts
@drop:      lda #$ff
            sta HeldSlot
            lda #$22            ; it falls off the screen, like a defeated one
            sta Enemy_State,x   ; (it would come to rest on the flagpole)
            jmp @show

; the shell goes in front of him, a little off the ground
HoldPlace:  ldy PlayerFacingDir
            lda Player_SprAttrib    ; close to him while he's in a pipe
            and #$20
            beq @far
            ldy #3
@far:       lda Player_X_Position
            clc
            adc HoldLo-1,y
            sta Enemy_X_Position,x
            lda Player_PageLoc
            adc HoldHi-1,y
            sta Enemy_PageLoc,x
            ldy #5
            lda PlayerSize      ; higher when he's big and standing up
            ora CrouchingFlag
            bne @y
            ldy #0
@y:         tya
            clc
            adc Player_Y_Position
            sta Enemy_Y_Position,x
            lda Player_Y_HighPos
            adc #0
            sta Enemy_Y_HighPos,x
            rts

; let go of it next to a wall: it would be inside, so put it where he is
OutOfWall:  stx tFree
            lda Enemy_Y_HighPos,x
            cmp #1
            bne @x
            lda Enemy_Y_Position,x  ; the row its middle is in
            clc
            adc #16
            bcs @x
            sec
            sbc #$20
            bcc @x
            and #$f0
            cmp #$d0
            bcs @x
            tay
            lda Enemy_X_Position,x  ; and the block-buffer column
            clc
            adc #8
            sta FTmp
            lda Enemy_PageLoc,x
            adc #0
            lsr a
            ror FTmp
            lda FTmp
            lsr a
            lsr a
            lsr a
            tax
            jsr BBPointer
            lda (ZP_BB),y
            pha
            asl a
            rol a
            rol a
            and #3
            tax
            pla
            cmp SolidFrom,x
            bcc @x
            ldx tFree
            lda Player_X_Position
            sta Enemy_X_Position,x
            lda Player_PageLoc
            sta Enemy_PageLoc,x
@x:         ldx tFree
            rts

.segment "RODATA"
; tables by PlayerFacingDir-1: right, left
HoldLo:     .byte 11, <(-11), 0     ; (third: in a pipe)
HoldHi:     .byte 0, $ff, 0
KickSpeed:  .byte $30, <(-$30)
WakeDir:    .byte 2, 1
WakeSpeed:  .byte <(-8), 8
; by GameEngineSubroutine: can he hold on to a shell then?
HoldWhen:   .byte 1,0,1,1,0,0,0,1, 1,1,1,0,1
; first solid metatile of each group of 64
SolidFrom:  .byte $10, $61, $88, $c4
; 100 200 400 800 1000 2000 4000 8000 1UP
StarPoints: .byte 1, 2, 3, 5, 6, 7, 8, 10, 11
; for the screen: white letters there, then the line under the top score
RuleText:   .byte $23, $f2, 4, $58, $5a, $5a, $52
            .byte $23, $2a, 12
RuleTextLen = * - RuleText
.charmap $20, $24
.repeat 10, i
.charmap $30+i, i
.endrepeat
.repeat 26, i
.charmap $41+i, 10+i
.endrepeat
RuleNames:  .byte "NORMAL RULES"
            .byte "HOLD SHELLS "
            .byte " STAR 1UPS  "
            .byte "HOLD AND 1UP"
; per enemy kind: bit 0 comes back after leaving the screen, bit 1 walks
Comeback:
            .byte 3,0,3,3,0,1,3,1, 0,0,1,1,1,1,1,1     ; $00-$0F
            .byte 1,1,1,0,0,0,0,0, 0,0,0,1,1,1,1,1     ; $10-$1F
            .byte 0,0,0,0,1,1,1,1, 1,1,1,1,1,1,0,0     ; $20-$2F
            .byte 0,0,0,0,0,0,0,1, 1,1,1,1,1,1,1,0     ; $30-$3F
            .res 192, 0

; start of each page's 208 bytes in the copy
PageLo:
.repeat MAXPAGES, i
            .byte <(MapBase + i * 208)
.endrepeat
PageHi:
.repeat MAXPAGES, i
            .byte >(MapBase + i * 208)
.endrepeat
