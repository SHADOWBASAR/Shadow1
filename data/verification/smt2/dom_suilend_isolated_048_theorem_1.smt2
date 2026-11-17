; benchmark generated from python API
(set-info :status unknown)
(declare-fun old_config () (_ BitVec 64))
(declare-fun new_limit () (_ BitVec 64))
(assert
 (let ((?x7 ((_ extract 40 40) old_config)))
 (= (_ bv1 1) ?x7)))
(assert
 (let ((?x28 ((_ extract 39 0) old_config)))
 (= (_ bv10000000 40) ?x28)))
(assert
 (let ((?x32 ((_ extract 39 0) new_limit)))
 (= (_ bv500000000 40) ?x32)))
(assert
 (let ((?x32 ((_ extract 39 0) new_limit)))
(let ((?x38 (concat (concat ((_ extract 63 41) old_config) (_ bv0 1)) ?x32)))
(= (_ bv0 1) ((_ extract 40 40) ?x38)))))
(check-sat)
