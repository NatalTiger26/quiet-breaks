# Sourced by every SCORED job body. It stops the job unless prereg.md is signed, then
# points the runner at the scored cache. Pilot trials never mix with scored ones.
#
# Signed means: the status line no longer says DRAFT, and both rows of the signature
# table have a date and a signature. PREREG overrides the path (for the test).
PREREG=${PREREG:-$HOME/agentgate/prereg.md}
if grep -q '^\*\*Status: DRAFT' "$PREREG"; then
  echo "scored_guard: $PREREG is still a DRAFT. Not running scored trials." >&2
  exit 3
fi
unsigned=$(awk -F'|' '/^\| *\| *Ajay (Sharma|Choudhary) *\|/ {
  d=$4; s=$5; gsub(/ /, "", d); gsub(/ /, "", s); if (d == "" || s == "") n++; seen++
} END { print (seen == 2 ? n + 0 : "missing") }' "$PREREG")
if [ "$unsigned" != "0" ]; then
  echo "scored_guard: the signature table in $PREREG is not complete ($unsigned). Not running scored trials." >&2
  exit 3
fi
export GATE_TRIALS=/scratch/$USER/agentgate-trials-scored
mkdir -p "$GATE_TRIALS"
echo "scored_guard: prereg.md is signed. Scored cache: $GATE_TRIALS"
