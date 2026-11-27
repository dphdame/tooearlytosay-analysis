import numpy as np
# Actual packet keys include two-, three-, and four-flaw packets.
planted = np.array([3,3,4,2,4,2,3,2,4,3,4,2,3,2,4])
assert planted.sum() == 45
a_detect = planted.astype(float)  # Claude finds every full-packet flaw.
b_detect = np.array([3,3,4,2,4,2,3,2,3.75,3,3,2,3,2,4])
a_false = np.array([0,0,.75,.25,0,1.25,0,0,.75,0,0,0,.5,0,0])
b_false = np.zeros(15)
both_detect = b_detect  # Average overlap over all cross-family worker pairs.
weights = np.array([0, .5, 1, 2])
for w in weights:
    value_a, value_b = a_detect-w*a_false, b_detect-w*b_false
    value_both = planted-w*(a_false+b_false)  # Additive false alarms cancel.
    interaction = value_both-value_a-value_b
    assert np.allclose(interaction, -both_detect)  # We recover the per-packet identity.
    assert np.isclose(interaction.mean(), -2.9166666666666665)
# Rows: Codex slices, 2+2 same, 2+2 cross, two-family slice mean, Claude slices.
true_positive, false_alarm = np.array([43,43,42,43,43])/15, np.array([0,1,2,4,8])/15
value = true_positive[:, None]-false_alarm[:, None]*weights
assert np.allclose(value, [[43/15]*4, [43/15,17/6,2.8,41/15], [2.8,41/15,8/3,38/15], [43/15,41/15,2.6,7/3], [43/15,2.6,7/3,1.8]])
assert np.allclose(value[0], 2.8666666666666667)
print("Cross-family union interaction:", interaction.mean(), "\nVerified values:", value)
