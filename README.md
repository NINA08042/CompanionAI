# CompanionAI

这个 README 面向以下场景：

- 你已经拿到了项目代码压缩包
- 你已经拿到了可直接使用的 `backend/.env`

你只需要按下面步骤操作。

## 1. 解压项目

把压缩包解压到本地，进入项目目录。

## 2. 放好 `.env`

把我提供的 `.env` 文件放到：

```bash
backend/.env
```

如果目录里已经有这个文件，直接覆盖即可。

## 3. 安装必须的软件

先确保电脑上已经安装：

- Python 3.11
- Node.js 和 npm
- MongoDB

## 4. 启动 MongoDB

如果你本机已经装好了 MongoDB，先把它启动。

如果你用 Docker，可以执行：

```bash
docker run -d --name companionai-mongo -p 27017:27017 mongo:7
```

## 5. 打开终端，进入项目目录

例如：

```bash
cd /你的项目目录/CompanionAI
```

## 6. 创建 Python 运行环境并安装依赖

```bash
python3.11 -m venv .backend-run-venv
source .backend-run-venv/bin/activate
python -m pip install --upgrade pip
pip install -r backend/requirements.txt
```

## 7. 安装前端依赖

```bash
cd frontend/live2d-widget
npm install
cd ../..
```

## 8. 启动项目

命令行启动：

```bash
./scripts/start_local.sh
```

如果你是 macOS，也可以直接双击：

- [启动助手.command](/Users/xixi/GitSource/work/启动助手.command)

## 9. 打开网页

启动成功后，访问：

- `http://127.0.0.1:5001/`

## 常见问题

### 提示“未找到 backend/.env”

说明 `.env` 没放对位置。  
请确认文件路径是：

```bash
backend/.env
```

### 提示“未找到 Python 运行环境”

说明第 6 步还没完成。  
重新执行第 6 步。

### 提示“未检测到 npm”

说明电脑还没安装 Node.js。  
安装后重新执行第 7 步。

### 提示“MongoDB 未就绪”

说明 MongoDB 没启动。  
先启动 MongoDB，再重新执行第 8 步。

## 最短版

如果你已经装好了 Python、Node.js、MongoDB，并且已经拿到了 `.env`，那就只做这几步：

```bash
cd /你的项目目录/CompanionAI
python3.11 -m venv .backend-run-venv
source .backend-run-venv/bin/activate
pip install -r backend/requirements.txt
cd frontend/live2d-widget && npm install && cd ../..
./scripts/start_local.sh
```

然后打开：

```bash
http://127.0.0.1:5001/
```
