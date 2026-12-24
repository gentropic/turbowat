# Reset clears z and fp. LOAD8 one z reads its own first byte (01).
# Keep the two most frequent branch targets in registers.
load8 one z
const k next
const lr result
const four 4
const ip 0x4000
const base 0x10000
const sp 0x7fff4

next:
load8 u ip
add ip one
mov t u
const b 26
sub t b
jneg t regular
mov v u
const b 128
sub v b
jneg v small
const b 64
sub v b
slot:
add v v
add v v
add v fp
word:
load32 v v
jmp lr
load:
add v base
jz z word
small:
const b 55
mov v u
sub v b
jmp lr

# Pop a common operand. Non-consuming handlers put it back.
regular:
pop v sp
mov x v
jz u stop
sub u one
jz u literal
sub u one
jz u slot
sub u one
jz u put
sub u one
jz u load
sub u one
jz u byte
sub u one
jz u store
sub u one
jz u store8
sub u one
mov t u
const b 7
sub t b
jneg t binary
mov u t
jz u eqz
sub u one
jz u less
sub u one
jz u greater
sub u one
jz u branch
sub u one
jz u bz
sub u one
jz u call
sub u one
jz u enter
sub u one
jz u ret
sub u one
jz u input
sub u one
jz u output
# EXEC(code, data, clear, arg), offsets relative to current base.
exec:
pop t sp
pop y sp
pop u sp
push sp ip
push sp base
mov ip base
add ip u
add base y
mov v x
mov a base
clear:
jz t result
store8 a z
add a one
sub t one
jz z clear

literal:
push sp v
pop v ip
jmp lr

put:
pop v sp
add x x
add x x
add x fp
store32 x v
jmp k

byte:
add x base
load8 v x
jmp lr
store:
pop v sp
add v base
store32 v x
jmp k
store8:
pop v sp
add v base
store8 v x
jmp k

binary:
pop v sp
jz u plus
sub u one
jz u minus
sub u one
jz u multiply
sub u one
jz u band
sub u one
jz u bor
sub u one
jz u bxor
# Arithmetic right shift by the low five bits of x.
const t 31
and x t
const t 0x80000000
and t v
shift:
jz x result
shr v
add v t
sub x one
jz z shift
plus:
add v x
jmp lr
minus:
sub v x
jmp lr
multiply:
mov y v
mov v z
product:
jz x result
mov t x
and t one
jz t even
add v y
even:
add y y
shr x
jz z product
band:
and v x
jmp lr
bor:
mov t v
and t x
xor v t
bxor:
xor v x
jmp lr

eqz:
jz x yes
jz z no
less:
pop v sp
jz z compare
greater:
pop x sp
# v < x. Subtract only for equal signs to avoid signed overflow.
compare:
mov t v
xor t x
jneg t sign
sub v x
sign:
jneg v yes
no:
mov v z
jmp lr
yes:
mov v one
jmp lr

bz:
jz x taken
add ip four
jmp k
branch:
push sp v
taken:
pop v ip
add ip v
jmp k
call:
push sp v
mov v ip
add v four
push sp v
jz z taken
enter:
push sp fp
mov fp sp
clearcell:
jz x next
sub x one
push sp z
jz z clearcell
ret:
pop v sp
mov sp fp
pop fp sp
pop ip sp
add x x
add x x
add sp x
jmp lr

input:
push sp v
const a -1
load8 v a
sub a one
load8 t a
jz t result
const v -1
jmp lr
output:
const a -1
store8 a x
jmp lr

stop:
pop base sp
pop ip sp
jz ip poweroff
mov v x
jmp lr
poweroff:
const a -2
store8 a x

result:
push sp v
jmp k
