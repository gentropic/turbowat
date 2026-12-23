(component
  ;; component.py replaces this empty module with the TurboWAT binary.
  (core module)
  (core instance $tw (instantiate 0))
  (alias core export $tw "memory" (core memory $memory))
  (core module $adapter
    (import "tw" "memory" (memory 2 2))
    (import "tw" "shift" (func $area (param i32 i32) (result i32)))
    ;; No callbacks or dynamic allocations. Reserve [0,8) until the
    ;; host consumes the result and [8,20) for a private input copy.
    (func (export "shift") (param i32 i32 i32) (result i32)
      (i32.store (i32.const 8) (local.get 0))
      (i32.store (i32.const 12) (local.get 1))
      (i32.store (i32.const 16) (local.get 2))
      (if (call $area (i32.const 0) (i32.const 8)) (then unreachable))
      (i32.const 0)))
  (core instance $api (instantiate $adapter (with "tw" (instance $tw))))
  (type $point (record (field "x" s32) (field "y" s32)))
  (import "point" (type $public (eq $point)))
  (func (export "shift") (param "p" $public) (param "dx" s32) (result $public)
    (canon lift (core func $api "shift") (memory $memory))))
