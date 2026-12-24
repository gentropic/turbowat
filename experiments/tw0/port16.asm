# Sixteen-operation port. lr holds the address of result.
const lr result
const z 0
const one 1
const four 4
const ip 0x4000
const base 0x10000
const fp 0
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
jz z slot
small:
const b 55
mov v u
sub v b
jmp lr

# Pop a common operand. Non-consuming handlers put it back.
regular:
pop v sp
dispatch:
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
jz z exec

literal:
push sp v
immediate:
pop v ip
jmp lr

slot:
add v v
add v v
mov a fp
add a v
load32 v a
jmp lr
put:
pop v sp
putvalue:
add x x
add x x
mov a fp
add a x
store32 a v
jz z next

load:
mov a base
add a x
load32 v a
jmp lr
byte:
add x base
load8 v x
jmp lr
store:
pop v sp
storevalue:
mov a base
add a v
mov v x
store32 a v
jz z next
store8:
pop v sp
storebyte:
add v base
store8 v x
jz z next

binary:
pop v sp
combine:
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
pop v sp
reverse:
mov t v
mov v x
mov x t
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

branch:
push sp v
jz z taken
bz:
jz x taken
add ip four
jz z next
taken:
pop v ip
relative:
add ip v
jz z next
call:
push sp v
savepc:
mov v ip
add v four
push sp v
jz z taken
enter:
mov v fp
push sp v
locals:
mov fp sp
clearcell:
jz x next
sub x one
mov v z
push sp v
jz z clearcell
ret:
pop v sp
value:
mov y v
mov sp fp
pop v sp
frame:
mov fp v
pop v sp
returnpc:
mov ip v
add x x
add x x
add sp x
mov v y
jmp lr

input:
push sp v
receive:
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

# EXEC(code, data, clear, arg), offsets relative to current base.
exec:
pop v sp
count:
mov t v
pop v sp
data:
mov y v
pop v sp
code:
mov u v
mov v ip
push sp v
savebase:
mov v base
push sp v
start:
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
stop:
pop v sp
restore:
mov base v
pop v sp
resume:
jz v poweroff
mov ip v
mov v x
jmp lr
poweroff:
const a -2
store8 a x


result:
push sp v
jz z next
