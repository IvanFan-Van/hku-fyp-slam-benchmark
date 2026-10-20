每次改动后，请使用 git 管理项目版本，并遵循以下规则：
1. 保持 main 分支干净，并按以下方式管理对应改动：
  1.1 如果是对文档进行改动，则无需创建新分支，但提交 commit 时需要添加 (docs) 前缀，例如 "(docs) <commit_message>"。
  1.2 如果是修复 bug, 则创建 fix/<branch_name> 分支
  1.3 如果是添加 feature (不影响现有功能, 不会造成兼容性问题), 则创建 feat/<branch_name> 分支
  1.4 如果是优化或重构类改动 (不变动原功能), 则创建 optim/<branch_name> 或是 refac/<branch_name>
2. 请一直使用 --no-ff 参数合并分支.
3. 在每次执行合并前询问用户获得许可