pipeline {
    agent any
    environment {
        API_IMAGE = "yash9886/study-buddy"
        WEB_IMAGE = "yash9886/study-buddy-web"
        OVERLAY = "deploy/k8s/overlays/demo/kustomization.yaml"
        DOCKER_HUB_CREDENTIALS_ID = "dockerhub-token"
        IMAGE_TAG = "v${BUILD_NUMBER}"
    }
    stages {
        stage('Checkout Github') {
            steps {
                echo 'Checking out code from GitHub...'
                checkout scmGit(branches: [[name: '*/main']], extensions: [], userRemoteConfigs: [[credentialsId: 'github-token', url: 'https://github.com/yashsinghal2004/Study-Buddy']])
            }
        }        
        stage('Build Docker Images') {
            parallel {
                stage('API (backend/)') {
                    steps {
                        script {
                            apiImage = docker.build("${API_IMAGE}:${IMAGE_TAG}", "./backend")
                        }
                    }
                }
                stage('Web (frontend/)') {
                    steps {
                        script {
                            webImage = docker.build("${WEB_IMAGE}:${IMAGE_TAG}", "./frontend")
                        }
                    }
                }
            }
        }
        stage('Push Images to DockerHub') {
            steps {
                script {
                    docker.withRegistry('https://registry.hub.docker.com' , "${DOCKER_HUB_CREDENTIALS_ID}") {
                        apiImage.push("${IMAGE_TAG}")
                        webImage.push("${IMAGE_TAG}")
                    }
                }
            }
        }
        stage('Update Image Tags in Kustomize Overlay') {
            steps {
                sh '''
                sed -i "/name: yash9886\/study-buddy$/{n;s/newTag: .*/newTag: ${IMAGE_TAG}/}" ${OVERLAY}
                sed -i "/name: yash9886\/study-buddy-web$/{n;s/newTag: .*/newTag: ${IMAGE_TAG}/}" ${OVERLAY}
                '''
            }
        }
        stage('Commit Updated YAML') {
            steps {
                script {
                    withCredentials([usernamePassword(credentialsId: 'github-token', usernameVariable: 'GIT_USER', passwordVariable: 'GIT_PASS')]) {
                        sh '''
                        git config user.name "yashsinghal2004"
                        git config user.email "yashsinghal9886@gmail.com"
                        git add ${OVERLAY}
                        git commit -m "Update image tag to ${IMAGE_TAG}" || echo "No changes to commit"
                        git push https://${GIT_USER}:${GIT_PASS}@github.com/yashsinghal2004/Study-Buddy.git HEAD:main
                        '''
                    }
                }
            }
        }
        stage('Install Kubectl & ArgoCD CLI Setup') {
            steps {
                sh '''
                echo 'installing Kubectl & ArgoCD cli...'
                curl -LO "https://dl.k8s.io/release/$(curl -L -s https://dl.k8s.io/release/stable.txt)/bin/linux/amd64/kubectl"
                chmod +x kubectl
                mv kubectl /usr/local/bin/kubectl
                curl -sSL -o /usr/local/bin/argocd https://github.com/argoproj/argo-cd/releases/latest/download/argocd-linux-amd64
                chmod +x /usr/local/bin/argocd
                '''
            }
        }
        stage('Apply Kubernetes & Sync App with ArgoCD') {
            steps {
                script {
                    kubeconfig(credentialsId: 'kubeconfig', serverUrl: 'https://192.168.49.2:8443') {
                        sh '''
                        argocd login 35.226.211.177:31704 --username admin --password $(kubectl get secret -n argocd argocd-initial-admin-secret -o jsonpath="{.data.password}" | base64 -d) --insecure
                        argocd app sync study-buddy
                        '''
                    }
                }
            }
        }
        
    }
}
