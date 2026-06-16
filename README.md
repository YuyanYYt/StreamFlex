# StreamFlex

StreamFlex 现在是同一 Git 仓库管理的前后端分离项目。

## 项目结构

- `frontend/`：Vue 3 + Vite 前端项目。
- `backend/`：Spring Boot + Maven 后端项目。

## 常用命令

首次运行前安装前端依赖：

```bash
npm install --prefix frontend
```

在仓库根目录执行：

```bash
npm run dev:frontend
npm run dev:backend
npm run build:frontend
npm run build:backend
```

也可以分别进入子项目运行：

```bash
cd frontend
npm run dev
```

```bash
cd backend
mvn spring-boot:run
```

前端开发服务器仍通过 `frontend/vite.config.js` 将 `/api`、`/media`、`/images`、`/uploads` 代理到 `127.0.0.1:8080` 的后端服务。
