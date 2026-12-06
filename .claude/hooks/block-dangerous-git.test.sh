#!/usr/bin/env bash
# Pipes each case into block-dangerous-git.sh as a Bash tool call and checks
# the exit code: 2 blocks the call, 0 lets it run.
# Run: bash .claude/hooks/block-dangerous-git.test.sh

HOOK="$(dirname "$0")/block-dangerous-git.sh"
failed=0
total=0

expect() {
  local want=$1 command=$2 got
  jq -n --arg c "$command" '{tool_input: {command: $c}}' | bash "$HOOK" 2>/dev/null
  got=$?
  total=$((total + 1))
  if [ "$got" != "$want" ]; then
    failed=$((failed + 1))
    printf 'FAIL want %s got %s: %s\n' "$want" "$got" "$command"
  fi
}

# Force pushes
expect 2 'git push --force'
expect 2 'git push -f'
expect 2 'git push --force-with-lease'
expect 2 'git push origin +main'
expect 2 'git -C x push --force'
expect 0 'git push'
expect 0 'git push -u origin feat/x'

# Resets, cleans, branch deletes
expect 2 'git reset --hard'
expect 0 'git reset --soft HEAD~1'
expect 2 'git clean -fd'
expect 2 'git clean -xfd'
expect 0 'git clean -n'
expect 2 'git branch -D x'
expect 2 'git branch --delete --force x'
expect 0 'git branch -d x'

# Checkout and restore over the worktree
expect 2 'git checkout .'
expect 2 'git checkout -- .'
expect 0 'git checkout main'
expect 2 'git restore .'
expect 2 'git restore -- .'
expect 2 'git restore --worktree .'
expect 2 'git restore -W .'
expect 2 'git restore --staged --worktree .'
expect 2 'git restore --worktree --staged .'
expect 2 'git restore -SW .'
expect 0 'git restore apps/x.ts'

# Unstaging leaves the worktree alone
expect 0 'git restore --staged .'
expect 0 'git restore -S .'
expect 0 'git restore --staged -- .'
expect 0 'git restore --staged apps/x.ts'

# Skipping the pre-commit verify
expect 2 'git commit --no-verify -m x'
expect 2 'git commit -nm x'
expect 2 'git commit -an'
expect 2 'git add . && git commit -n'
expect 0 'git commit -m "skip with --no-verify"'
expect 0 'git commit --amend --no-edit'
expect 0 'git commit -am x'
expect 0 'git commit -S -m x'

# Only the git invocation is checked
expect 2 'cd x && git reset --hard'
expect 2 'git status; git push -f'
expect 2 '(git clean -fdx)'
expect 2 'sudo git reset --hard'
expect 2 'env A=1 git reset --hard'
expect 2 $'echo hi\ngit reset --hard'
expect 0 'gh pr create --body "never git push --force"'
expect 0 'git commit -m "undo with git reset --hard"'
expect 0 'echo git reset --hard'

# Heredoc text is data, not a command
expect 0 $'cat > /tmp/issue.md <<\'EOF\'\nUnstage, never run:\ngit restore .\nEOF'
expect 0 $'cat > /tmp/issue.md <<EOF\ngit reset --hard\nit\'s gone\nEOF'
expect 0 $'cat <<-EOF\n\tgit push --force\n\tEOF'
expect 0 $'git commit -F - <<\'EOF\'\nfix: stop git checkout .\nEOF'
expect 0 $'git commit -m "$(cat <<\'EOF\'\nfix: stop git reset --hard\nEOF\n)"'
expect 2 $'cat > /tmp/x <<\'EOF\'\ntext\nEOF\ngit reset --hard'
expect 2 $'cat <<EOF | git push --force\nx\nEOF'
expect 2 'git push --force <<<"$x"'
expect 0 $'git commit -m "$(cat <<\'EOF\'\nfix: say "git reset --hard" isn\'t allowed\nEOF\n)"'

# A heredoc a shell reads runs, so its text is checked
expect 2 $'bash <<EOF\ngit reset --hard\nEOF'
expect 2 $'sh -s <<\'EOF\'\ngit push -f\nEOF'
expect 2 $'ssh host <<EOF\ngit clean -fdx\nEOF'
expect 0 $'cat > run.sh <<EOF\ngit reset --hard\nEOF'

# A << that doesn't open a heredoc hides nothing
expect 2 $'echo "<<EOF"\ngit reset --hard\nEOF'
expect 2 $'# <<EOF\ngit reset --hard\nEOF'
expect 2 $'x=$((1 << 2))\ngit reset --hard\nfoo\n2'

echo "$((total - failed)) of $total pass"
[ "$failed" -eq 0 ]
