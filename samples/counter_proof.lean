import Lean

namespace CounterProof

-- A store is a function from storage locations to integers.
def write (store : Nat → Int) (location : Nat) (value : Int) : Nat → Int :=
  fun i => if i = location then value else store i

def increment (store : Nat → Int) (counter : Nat) : Nat → Int :=
  write store counter (store counter + 1)

def FitsInt32 (value : Int) : Prop :=
  -2147483648 ≤ value ∧ value ≤ 2147483647

-- This establishes the write footprint for the model's single assignment.
theorem increment_footprint (store : Nat → Int) (counter other : Nat)
    (distinct : other ≠ counter) :
    increment store counter other = store other := by
  simp [increment, write, distinct]

-- Distinct locations are supplied by the ownership model. The precondition
-- and the Int32 type of the input supply the arithmetic facts.
theorem increment_contract (store : Nat → Int) (counter spare : Nat)
    (distinct : spare ≠ counter)
    (inputFits : FitsInt32 (store counter))
    (belowMax : store counter < 2147483647) :
    FitsInt32 (increment store counter counter) ∧
    increment store counter counter = store counter + 1 ∧
    increment store counter spare = store spare := by
  have nextFits : FitsInt32 (store counter + 1) := by
    obtain ⟨lower, _⟩ := inputFits
    constructor <;> omega
  have updated : increment store counter counter = store counter + 1 := by
    simp [increment, write]
  refine ⟨?_, updated, increment_footprint store counter spare distinct⟩
  rw [updated]
  exact nextFits

end CounterProof
